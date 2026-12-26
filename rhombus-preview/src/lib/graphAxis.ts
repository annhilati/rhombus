/** Reject axes whose width would underflow or overflow during projection. */
export function usableRange(min: number, max: number) {
  return max > min && Number.isFinite(max - min)
}

/** Use integer indices, never repeated addition of a potentially sub-ULP step. */
export function getNiceTicks(min: number, max: number, maxTicks = 5) {
  if (min === max && Number.isFinite(min)) {
    const pad = Math.max(1, Math.abs(min) * 0.01)
    return {
      ticks: [min],
      niceMin: Math.max(-Number.MAX_VALUE, min - pad),
      niceMax: Math.min(Number.MAX_VALUE, max + pad),
    }
  }
  if (!usableRange(min, max)) return { ticks: [], niceMin: 0, niceMax: 1 }

  const limit = Number.isFinite(maxTicks) ? Math.min(64, Math.max(2, Math.floor(maxTicks))) : 5
  const raw = (max - min) / (limit - 1)
  const unit = 10 ** Math.floor(Math.log10(raw))
  for (const factor of [1, 2, 5, 10, 20]) {
    const step = factor * unit
    if (!(step >= raw && step > 0 && Number.isFinite(step))) continue
    const first = Math.floor(min / step)
    const last = Math.ceil(max / step)
    const count = last - first + 1
    if (!Number.isSafeInteger(first) || !Number.isSafeInteger(last) || count < 2 || count > limit) continue
    const ticks = Array.from({ length: count }, (_, i) => (first + i) * step)
    const niceMin = ticks[0], niceMax = ticks[count - 1]
    if (niceMin <= min && niceMax >= max && usableRange(niceMin, niceMax)
        && ticks.every((t, i) => i === 0 || t > ticks[i - 1])) {
      return { ticks, niceMin, niceMax }
    }
  }
  // The range can be as small as one representable step at this magnitude.
  return { ticks: [min, max], niceMin: min, niceMax: max }
}

export function formatTick(n: number) {
  return Number.isInteger(n) ? String(n) : String(Number(n.toPrecision(6)))
}
