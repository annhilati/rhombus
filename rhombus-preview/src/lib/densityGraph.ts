import {
  DensityFunction, Holder, Interval, NoiseGeneratorSettings, NoiseRouter, RandomState, XoroshiroRandom
} from 'deepslate'
import { getNiceTicks, usableRange } from './graphAxis'

/** Only density inputs, including array and spline entries. Stop at file boundaries. */
export function densityReferences(root: DensityFunction) {
  const refs = new Set<string>()
  const visitor: DensityFunction.Visitor = {
    apply(node) {
      if (node instanceof DensityFunction.HolderHolder) {
        const key = node.holder.key()
        if (key) refs.add(key.toString())
      } else {
        node.mapChildren(visitor)
      }
      return node
    }
  }
  visitor.apply(root)
  return [...refs].sort()
}

function prepare(root: DensityFunction, seed: bigint) {
  const settings = NoiseGeneratorSettings.create({
    noise: { minY: 0, height: 256 },
    noiseRouter: NoiseRouter.create({ finalDensity: root }),
  })
  return new RandomState(settings, seed).router.finalDensity
}

class CurveInput extends DensityFunction {
  compute(): number { throw new Error('Unbound curve input') }
  mapChildren() { return this }
  range() { return Interval.INFINITE }
}

/** Substitute the input on a private graph without changing any registry entries. */
function bindInput(root: DensityFunction, ref: string, input: CurveInput) {
  const resolved = new Map<string, DensityFunction>()
  const active = new Set<string>()
  const visitor: DensityFunction.Visitor = {
    apply(node) {
      if (node instanceof DensityFunction.HolderHolder) {
        const id = node.holder.key()
        if (id) {
          const key = id.toString()
          if (key === ref) return input
          if (active.has(key)) throw new Error(`Circular density reference: ${key}`)
          let bound = resolved.get(key)
          if (!bound) {
            active.add(key)
            bound = new DensityFunction.HolderHolder(Holder.direct(visitor.apply(node.holder.value()), id))
            active.delete(key)
            resolved.set(key, bound)
          }
          return bound
        }
      }
      return node.mapChildren(visitor)
    }
  }
  return visitor.apply(root)
}

export function sampleCurve(root: DensityFunction, ref: string, from: number, to: number, seed = 0n) {
  const safeMinX = Math.min(from, to), safeMaxX = Math.max(from, to)
  if (!usableRange(safeMinX, safeMaxX)) throw new Error('Choose two finite, distinct curve bounds.')
  const input = new CurveInput()
  const prepared = prepare(bindInput(root, ref, input), seed)

  // Keep the seeded samplers. Rebuild only paths to the varying input so that
  // coordinate caches (cache, interpolated and upscale) never cross samples.
  const independent = new Set<DensityFunction>()
  function sample(x: number) {
    const mapped = new Map<DensityFunction, DensityFunction>([[input, new DensityFunction.Constant(x)]])
    function visit(node: DensityFunction): DensityFunction {
      if (independent.has(node)) return node
      const previous = mapped.get(node)
      if (previous) return previous
      let changed = false
      const result = node.mapChildren({
        apply(child) {
          const next = visit(child)
          if (next !== child) changed = true
          return next
        }
      })
      if (!changed) {
        independent.add(node)
        return node
      }
      mapped.set(node, result)
      return result
    }
    return visit(prepared).compute({ x: 0, y: 0, z: 0 })
  }

  const points = []
  let actualMinY = Infinity, actualMaxY = -Infinity
  const steps = 1000
  for (let i = 0; i <= steps; i++) {
    const x = i === steps ? safeMaxX : safeMinX + (i / steps) * (safeMaxX - safeMinX)
    if (points.length && x <= points[points.length - 1].x) continue
    const y = sample(x)
    if (!Number.isFinite(y)) continue
    actualMinY = Math.min(actualMinY, y)
    actualMaxY = Math.max(actualMaxY, y)
    points.push({ x, y })
  }
  if (points.length < 2 || !Number.isFinite(actualMaxY - actualMinY)) {
    throw new Error('Not enough finite points in this range to plot a curve.')
  }
  return { type: 'curve' as const, points, actualMinY, actualMaxY, safeMinX, safeMaxX }
}

export function sampleDistribution(root: DensityFunction, seed = 0n) {
  const density = prepare(root, seed)
  // Use the same block positions across edits and seeds for comparable histograms.
  const random = XoroshiroRandom.create(0n)
  const values: number[] = []
  for (let i = 0; i < 10000; i++) {
    const x = random.nextInt(20000) - 10000
    const y = random.nextInt(256) - 128
    const z = random.nextInt(20000) - 10000
    const value = density.compute({ x, y, z })
    if (Number.isFinite(value)) values.push(value)
  }
  if (!values.length) throw new Error('No finite samples to plot.')
  values.sort((a, b) => a - b)
  const trim = Math.floor(values.length * 0.005)
  let minV = values[trim], maxV = values[values.length - 1 - trim]
  if (minV === maxV) {
    const bounds = getNiceTicks(minV, maxV)
    minV = bounds.niceMin
    maxV = bounds.niceMax
  }
  if (!usableRange(minV, maxV)) throw new Error('Sample range is too wide to plot.')
  const bins = 50
  const histogram = new Array<number>(bins).fill(0)
  for (let i = trim; i < values.length - trim; i++) {
    const bin = Math.floor(((values[i] - minV) / (maxV - minV)) * bins)
    histogram[Math.min(bins - 1, bin)]++
  }
  return { type: 'distribution' as const, histogram, minV, maxV, maxCount: Math.max(...histogram), bins }
}
