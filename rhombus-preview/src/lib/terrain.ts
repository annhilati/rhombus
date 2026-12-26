import type { NoiseSettings } from 'deepslate'
import type { ViewState } from '../components/CanvasVisualizer'
import type { RhombusContextFile } from '../types'

export interface TerrainSetup {
    seed: bigint
    settings: unknown
    contextFiles: RhombusContextFile[]
    vanilla: typeof import('./deepslate').vanillaCache
}

export interface ChunkPosition {
    cx: number
    cz: number
}

export interface TerrainChunk {
    blocks: Uint16Array
    palette: string[]
}

export function chunkLimit(height: number) {
    // Limit both the number of builds and the retained block indices (48 MiB).
    if (!Number.isInteger(height) || height < 1 || height > 4096) {
        throw new Error('Terrain preview requires a height between 1 and 4096 blocks')
    }
    return Math.min(256, Math.floor(48 * 1024 * 1024 / (16 * 16 * height * Uint16Array.BYTES_PER_ELEMENT)))
}

export function blockName(chunk: TerrainChunk, x: number, relativeY: number, z: number) {
    return chunk.palette[chunk.blocks[(relativeY * 16 + (x & 15)) * 16 + (z & 15)]]
}

export interface Tile extends ChunkPosition {
    x: number
    y: number
    width: number
    height: number
}

interface Span {
    start: number
    end: number
    chunk: number
}

// Work in screen coordinates. A zoomed-out pixel can skip whole chunks.
function spans(values: Float64Array) {
    const result: Span[] = []
    for (let i = 0; i < values.length; i++) {
        const chunk = Math.floor(values[i] / 16)
        const last = result.at(-1)
        if (last?.chunk === chunk) last.end++
        else result.push({ start: i, end: i + 1, chunk })
    }
    return result
}

export function planTerrain(width: number, height: number, view: ViewState, noise: NoiseSettings) {
    if (!Number.isSafeInteger(noise.minY) || !Number.isSafeInteger(noise.minY + noise.height)) {
        throw new Error('Invalid terrain preview bounds')
    }
    const { panX, panY, panZ, viewMode, pixelSize, zoom } = view
    const top = viewMode === 'top'
    const xs = Float64Array.from({ length: width }, (_, i) =>
        Math.floor(panX + (i - width / 2) * pixelSize / zoom))
    const ys = Float64Array.from({ length: height }, (_, i) =>
        top ? Math.floor(view.yLevel) : Math.floor(panY - (i - height / 2) * pixelSize / zoom))
    const zs = Float64Array.from({ length: height }, (_, i) =>
        top ? Math.floor(panZ + (i - height / 2) * pixelSize / zoom) : Math.floor(view.zLevel))

    const limit = chunkLimit(noise.height)
    const tiles = new Map<string, Tile>()
    const inBounds = (y: number) => y >= noise.minY && y < noise.minY + noise.height
    const start = ys.findIndex(inBounds)
    if (start < 0) return { xs, ys, zs, tiles, clipped: false }

    // Crop before computing the Cartesian product. Never allocate one job per pixel.
    const columns = spans(xs)
    const rows = top ? spans(zs) : [{ start, end: ys.findLastIndex(inBounds) + 1, chunk: Math.floor(zs[0] / 16) }]
    const clipped = columns.length * rows.length > limit
    const rowCount = Math.min(rows.length, limit,
        Math.max(1, Math.floor(Math.sqrt(limit * rows.length / columns.length))))
    const colCount = Math.min(columns.length, Math.floor(limit / rowCount))
    const firstX = Math.floor((columns.length - colCount) / 2)
    const firstY = Math.floor((rows.length - rowCount) / 2)
    const visible: Tile[] = []
    for (const row of rows.slice(firstY, firstY + rowCount)) {
        for (const col of columns.slice(firstX, firstX + colCount)) {
            visible.push({
                cx: col.chunk, cz: row.chunk, x: col.start, y: row.start,
                width: col.end - col.start, height: row.end - row.start,
            })
        }
    }
    const distance = (t: Tile) => Math.abs(2 * t.x + t.width - width) + Math.abs(2 * t.y + t.height - height)
    for (const tile of visible.sort((a, b) => distance(a) - distance(b))) {
        tiles.set(`${tile.cx},${tile.cz}`, tile)
    }
    return { xs, ys, zs, tiles, clipped }
}

// Each worker and cache belong to one immutable settings / files / seed combination.
// A pan or slice change replaces only the worklist. At most one build can outlive it.
export class TerrainQueue {
    readonly cache = new Map<string, TerrainChunk>()
    private worker: Worker
    private limit: number
    private busy = false
    private frame?: number
    private pending = new Map<string, Tile>()
    private paint?: (tile: Tile, chunk: TerrainChunk) => void
    private onError?: (message: string) => void
    private error?: string

    constructor(worker: Worker, limit: number) {
        this.worker = worker
        this.limit = limit
        worker.onerror = event => {
            this.error = event.message || 'Terrain worker failed'
            this.onError?.(this.error)
            this.destroy()
        }
        worker.onmessage = ({ data }: MessageEvent<TerrainChunk & ChunkPosition>) => {
            this.frame = requestAnimationFrame(() => {
                this.busy = false
                const key = `${data.cx},${data.cz}`
                const tile = this.pending.get(key)
                if (tile) {
                    this.pending.delete(key)
                    if (this.cache.size === this.limit) this.cache.delete(this.cache.keys().next().value!)
                    this.cache.set(key, data)
                    this.paint?.(tile, data)
                }
                this.next()
            })
        }
    }

    private next() {
        const tile = this.pending.values().next().value
        if (!this.busy && tile) {
            this.busy = true
            this.worker.postMessage({ cx: tile.cx, cz: tile.cz })
        }
    }

    draw(tiles: Map<string, Tile>, paint: (tile: Tile, chunk?: TerrainChunk) => void, onError: (message: string) => void) {
        if (this.error) {
            onError(this.error)
            return
        }
        this.paint = paint
        this.onError = onError
        this.pending.clear()
        for (const [key, tile] of tiles) {
            const chunk = this.cache.get(key)
            if (chunk) {
                this.cache.delete(key)
                this.cache.set(key, chunk)
            } else {
                this.pending.set(key, tile)
            }
            paint(tile, chunk)
        }
        this.next()
        return () => {
            this.pending.clear()
            this.paint = undefined
            this.onError = undefined
        }
    }

    destroy() {
        this.worker.onmessage = this.worker.onerror = null
        this.worker.terminate()
        if (this.frame !== undefined) cancelAnimationFrame(this.frame)
        this.pending.clear()
        this.cache.clear()
    }
}
