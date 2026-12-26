import test from 'node:test'
import assert from 'node:assert/strict'
import { blockName, chunkLimit, planTerrain, TerrainQueue } from '../src/lib/terrain.ts'

const noise = { minY: -64, height: 384 }
const top = { panX: 0, panY: 64, panZ: 0, pixelSize: 2, zoom: 1, viewMode: 'top', yLevel: 64, zLevel: 0 }

test('a zoomed-out top view prioritizes the center and stays within the job and cache budget', () => {
    for (const zoom of [1, 0.1]) {
        const { tiles, clipped } = planTerrain(512, 384, { ...top, zoom }, noise)
        assert.equal(clipped, true)
        assert.ok(tiles.size > 0 && tiles.size <= 256)
        const first = tiles.values().next().value
        assert.ok(Math.abs(first.x - 256) <= first.width)
        assert.ok(Math.abs(first.y - 192) <= first.height)
    }
    for (const height of [16, 384, 1024, 4096]) {
        assert.ok(chunkLimit(height) * height * 16 * 16 * 2 <= 48 * 1024 * 1024)
    }
    for (const height of [0, -1, Infinity, 4097]) assert.throws(() => chunkLimit(height))
})

test('normal views cover each in-range pixel once and skip rows outside the world', () => {
    for (const viewMode of ['top', 'side']) {
        const view = { ...top, viewMode, panX: -45.2, panY: -63.8, panZ: 14.9, zLevel: -17, zoom: 1.4 }
        const { tiles, clipped, xs, ys, zs } = planTerrain(91, 62, view, noise)
        assert.equal(clipped, false)
        const coverage = new Uint8Array(91 * 62)
        for (const t of tiles.values()) {
            for (let y = t.y; y < t.y + t.height; y++) {
                for (let x = t.x; x < t.x + t.width; x++) {
                    assert.equal(t.cx, Math.floor(xs[x] / 16))
                    assert.equal(t.cz, Math.floor(zs[y] / 16))
                    coverage[y * 91 + x]++
                }
            }
        }
        for (const [i, count] of coverage.entries()) {
            assert.equal(count, Number(ys[Math.floor(i / 91)] >= -64))
        }
    }
    for (const yLevel of [-65, 320]) {
        assert.equal(planTerrain(512, 384, { ...top, yLevel }, noise).tiles.size, 0)
    }
})

function setup(t, capacity = 2) {
    const requests = []
    const frames = new Map()
    const worker = {
        postMessage: job => requests.push(job),
        terminate() { this.terminated = true },
    }
    const queue = new TerrainQueue(worker, capacity)
    globalThis.requestAnimationFrame = fn => { frames.set(1, fn); return 1 }
    globalThis.cancelAnimationFrame = id => frames.delete(id)
    t.after(() => {
        delete globalThis.requestAnimationFrame
        delete globalThis.cancelAnimationFrame
    })
    function complete(runFrame = true) {
        const blocks = new Uint16Array(512)
        blocks[511] = 1
        worker.onmessage({ data: { ...requests.at(-1), blocks, palette: ['air', 'stone'] } })
        if (runFrame) {
            const fn = frames.get(1)
            frames.clear()
            fn()
        }
    }
    return { worker, queue, requests, frames, complete }
}

const tiles = (...xs) => new Map(xs.map(cx => [`${cx},0`, { cx, cz: 0 }]))

test('only one outstanding job, obsolete frames ignored, cleanup cancels scheduled paints', t => {
    const { worker, queue, requests, frames, complete } = setup(t)
    const painted = []
    const paint = (tile, chunk) => { if (chunk) painted.push(tile.cx) }
    const cancel = queue.draw(tiles(1, 2), paint, assert.fail)
    assert.equal(requests.length, 1)
    cancel()
    queue.draw(tiles(3, 4), paint, assert.fail)
    assert.equal(requests.length, 1)
    complete()
    assert.deepEqual(painted, [])
    assert.deepEqual(requests.map(job => job.cx), [1, 3])
    complete()
    assert.deepEqual(painted, [3])
    complete(false)
    assert.equal(frames.size, 1)
    queue.destroy()
    assert.equal(frames.size, 0)
    assert.equal(worker.terminated, true)
    assert.equal(queue.cache.size, 0)
})

test('changing slices reuses full chunk data and eviction preserves the active tiles', t => {
    const { queue, requests, complete } = setup(t)
    queue.draw(tiles(-1, 0), () => {}, assert.fail)
    complete()
    complete()
    const chunk = queue.cache.get('-1,0')
    assert.equal(blockName(chunk, -1, 0, 15), 'air')
    assert.equal(blockName(chunk, -1, 1, 15), 'stone')
    queue.draw(tiles(-1), (_, cached) => assert.equal(cached, chunk), assert.fail)
    assert.equal(requests.length, 2)
    queue.draw(tiles(-1, 1), () => {}, assert.fail)
    complete()
    assert.deepEqual([...queue.cache.keys()], ['-1,0', '1,0'])
})

test('worker failures surface in the current draw and stop generation', t => {
    const { queue, worker, requests } = setup(t)
    const errors = []
    queue.draw(tiles(1, 2), () => {}, msg => errors.push(msg))
    worker.onerror({ message: 'invalid settings' })
    assert.deepEqual(errors, ['invalid settings'])
    assert.equal(worker.terminated, true)
    assert.equal(requests.length, 1)
})
