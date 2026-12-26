import assert from 'node:assert/strict'
import { registerHooks } from 'node:module'
import test from 'node:test'
import { DensityFunction, Identifier, Interval, WorldgenRegistries } from 'deepslate'
import { Actions, Model } from 'flexlayout-react'

// Use Node's TS support with the same extensionless helper imports as Vite.
const lib = new URL('../src/lib/', import.meta.url)
const hooks = registerHooks({
  resolve(name, context, next) {
    if (context.parentURL?.startsWith(lib.href) && name.startsWith('./') && !name.endsWith('.ts')) {
      return next(name + '.ts', context)
    }
    return next(name, context)
  }
})
const { loadDeepslateRuntime } = await import('../src/lib/deepslate.ts')
const { getNiceTicks } = await import('../src/lib/graphAxis.ts')
const { renderSplineSVG } = await import('../src/lib/splinePreview.ts')
const { DomainWarp, Upscale } = await import('../src/lib/deepslate-patch.ts')
const { densityReferences, sampleCurve, sampleDistribution } = await import('../src/lib/densityGraph.ts')
const { activeFileKey, activeDensityKey } = await import('../src/lib/workspace.ts')
const { editorTarget } = await import('../src/lib/registry.ts')
hooks.deregister()

const density = (id, content) => ({ registry: 'worldgen/density_function', id, content, language: 'json' })
const gradient = { type: 'minecraft:gradient', axis: 'x', tiling: 'clamp_to_edge',
  from_coordinate: -10000, to_coordinate: 10000, from_value: -1, to_value: 1 }
const lookup = id => WorldgenRegistries.DENSITY_FUNCTION.getOrThrow(Identifier.parse(id))

test('ticks progress across very narrow, large and subnormal domains', () => {
  for (const [min, max] of [[-5, 5], [0, 1e-18], [1e16, 1e16 + 2], [0, Number.MIN_VALUE],
      [Number.MAX_VALUE, Number.MAX_VALUE]]) {
    for (const limit of [5, 8]) {
      const { ticks, niceMin, niceMax } = getNiceTicks(min, max, limit)
      assert.ok(niceMin <= min && niceMax >= max && niceMin < niceMax)
      assert.ok(ticks.length > 0 && ticks.length <= limit)
      assert.ok(ticks.every((t, i) => Number.isFinite(t) && (!i || t > ticks[i - 1])))
      const spline = renderSplineSVG({ points: [{ location: min, value: 1 }, { location: max, value: 2 }] })
      assert.equal(spline.type, 'success')
      assert.doesNotMatch(atob(spline.svg.split(',')[1]), /NaN|Infinity/)
    }
  }
  assert.deepEqual(getNiceTicks(0, Infinity).ticks, [])
  assert.deepEqual(getNiceTicks(NaN, 0).ticks, [])
})

test('graph inputs are typed density references, including arrays and spline coordinates', () => {
  const root = DensityFunction.fromJson({
    type: 'minecraft:interval_select', input: gradient,
    functions: ['demo:left', 'right', { type: 'minecraft:noise', noise: 'demo:seed', shift_x: 'demo:left' },
      { type: 'minecraft:spline', spline: { coordinate: 'demo:axis', points: [
        { location: 0, value: 1, derivative: 0 }, { location: 1, value: 2, derivative: 0 }
      ] } }],
    thresholds: [-1, 0, 1]
  })
  assert.deepEqual(densityReferences(root), ['demo:axis', 'demo:left', 'minecraft:right'])
})

test('upscale distributions use reproducible integer block positions', () => {
  const files = [density('demo:g', gradient), density('demo:u', { type: 'minecraft:upscale', input: 'demo:g' })]
  loadDeepslateRuntime().registerFiles(files)
  const root = lookup('demo:u')
  const result = sampleDistribution(root)
  assert.equal(result.histogram.reduce((a, b) => a + b), 9900)
  assert.ok(result.minV < 0 && result.maxV > 0)
  assert.deepEqual(sampleDistribution(root), result)
  assert.equal(root.compute({ x: -0.5, y: 1.5, z: 1 }), root.compute({ x: -1, y: 1, z: 1 }))
})

test('curve input varies through coordinate caches without changing other tabs or registry entries', () => {
  const files = [
    density('demo:input', 42),
    density('demo:nested', { type: 'minecraft:cache', input: 'demo:input' }),
    density('demo:root', { type: 'minecraft:upscale',
      input: { type: 'minecraft:add', left: 'demo:input', right: 'demo:nested' } })
  ]
  loadDeepslateRuntime().registerFiles(files)
  const root = lookup('demo:root')
  const before = lookup('demo:input')
  const { points } = sampleCurve(root, 'demo:input', -1, 1)
  assert.equal(points.length, 1001)
  assert.ok(points.every(p => p.y === 2 * p.x))
  assert.equal(lookup('demo:input'), before)
  assert.equal(root.compute({ x: 0, y: 0, z: 0 }), 84)
  assert.throws(() => sampleCurve(root, 'demo:input', Infinity, 1))
  assert.throws(() => sampleCurve(root, 'demo:input', 10, 10))
  assert.throws(() => sampleCurve(DensityFunction.fromJson({ type: 'add', left: 'demo:input', right: 'demo:missing' }),
    'demo:input', -1, 1))
  assert.equal(lookup('demo:input'), before)
})

test('a snapshot is parsed once, errors follow the resolved registry and edits replace definitions', () => {
  const files = [
    density('demo:shared', { type: 'unknown:custom' }),
    { registry: 'worldgen/noise', id: 'demo:shared', content: { base_octave: -5, octave_count: 2 } },
    density('demo:sample', { type: 'noise', noise: 'demo:shared' }),
    density('demo:ref', { type: 'add', left: 'demo:shared', right: 3 })
  ]
  const runtime = loadDeepslateRuntime()
  runtime.registerFiles(files)
  const root = lookup('demo:sample')
  const sibling = loadDeepslateRuntime()
  sibling.registerFiles(files)
  assert.equal(lookup('demo:sample'), root)
  assert.deepEqual(sibling.errorsFor(files[2]), [])
  assert.match(sibling.errorsFor(files[3])[0].error, /unknown:custom/)
  assert.notDeepEqual(sampleDistribution(root, 1n), sampleDistribution(root, 2n))
  runtime.registerFiles([density('demo:sample', 9)])
  assert.notEqual(lookup('demo:sample'), root)
  assert.equal(lookup('demo:sample').compute(), 9)
  assert.deepEqual(runtime.parseErrors, [])
})

test('cubic overshoot stays inside reported bounds, warp truncates on both sides of zero', () => {
  const pulse = { compute: p => Number(p.x === 0 || p.x === 4), range: () => Interval.of(0, 1) }
  const cubic = new Upscale(pulse, { mode: 'interpolate_cubic', cellSize: 4 })
  const value = cubic.compute({ x: 2, y: 0, z: 0 })
  assert.equal(value, 1.125)
  assert.ok(cubic.range().max >= value && cubic.range().min <= -0.125)
  assert.deepEqual(new Upscale(pulse).range(), Interval.of(0, 1))
  for (const offset of [-1.000001, -0.999999, 0.999999, 1.000001]) {
    const warp = new DomainWarp({ compute: p => p.x }, { compute: () => offset })
    assert.equal(warp.compute({ x: 10, y: 0, z: 0 }), 10 + Math.trunc(offset))
  }
})

test('selecting and closing tabs follows the active config key, including duplicated tabs', t => {
  // FlexLayout allocates a container on tab creation, even without rendering.
  globalThis.document = { createElement: () => ({}) }
  t.after(() => { delete globalThis.document })
  const keys = ['worldgen/density_function::demo:u', 'worldgen/noise::demo:u']
  const files = [density('demo:u', 1), { registry: 'worldgen/noise', id: 'demo:u' }]
  assert.equal(editorTarget(files, 'demo:u', '  "noise": "demo:u"'), files[1])
  assert.equal(editorTarget(files, 'demo:u', '  "input": "demo:u"'), files[0])
  assert.equal(editorTarget(files.slice(1), 'demo:u', '  "input": "demo:u"'), undefined)
  const model = Model.fromJson({ global: {}, borders: [], layout: { type: 'row', children: [{ type: 'tabset', active: true,
    children: keys.map((fileKey, i) => ({ type: 'tab', id: 'tab' + i, config: { fileKey } })) }] } })
  model.doAction(Actions.selectTab('tab1'))
  assert.equal(activeFileKey(model), keys[1])
  assert.equal(activeDensityKey(files, activeFileKey(model)), null)
  model.doAction(Actions.selectTab('tab0'))
  assert.equal(activeFileKey(model), keys[0])
  assert.equal(activeDensityKey(files, activeFileKey(model)), keys[0])
  model.doAction(Actions.deleteTab('tab0'))
  assert.equal(activeFileKey(model), keys[1])
  model.doAction(Actions.deleteTab('tab1'))
  assert.equal(activeFileKey(model), null)
})
