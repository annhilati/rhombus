import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { NoiseSettings } from 'deepslate'
import CanvasVisualizer, { type CanvasVisualizerProps, type ViewState } from './CanvasVisualizer'
import type { RhombusContextFile } from '../types'
import { vanillaCache } from '../lib/deepslate'
import { normalizeRegistryName } from '../lib/registry'
import { blockName, chunkLimit, planTerrain, TerrainQueue, type TerrainSetup, type Tile } from '../lib/terrain'

interface TerrainVisualizerProps {
    file: RhombusContextFile
    contextFiles: RhombusContextFile[]
}

const BlockColors: Record<string, [number, number, number]> = {
    'minecraft:air': [167, 191, 214],
    'minecraft:water': [20, 80, 170],
    'minecraft:lava': [200, 100, 0],
    'minecraft:stone': [55, 55, 55],
    'minecraft:deepslate': [34, 34, 36],
    'minecraft:bedrock': [10, 10, 10],
    'minecraft:grass_block': [47, 120, 23],
    'minecraft:dirt': [64, 40, 8],
    'minecraft:gravel': [70, 70, 70],
    'minecraft:sand': [196, 180, 77],
    'minecraft:sandstone': [148, 135, 52],
    'minecraft:netherrack': [100, 40, 40],
    'minecraft:crimson_nylium': [144, 22, 22],
    'minecraft:warped_nylium': [28, 115, 113],
    'minecraft:basalt': [73, 74, 85],
    'minecraft:end_stone': [200, 200, 140],
}

export default function TerrainVisualizer({ file, contextFiles }: TerrainVisualizerProps) {
    const [notice, setNotice] = useState('')
    const session = useRef<{
        queue: TerrainQueue
        setup: TerrainSetup
        tiles: Map<string, Tile>
    } | null>(null)
    const registry = normalizeRegistryName(file.registry)
    const noise = useMemo(() => NoiseSettings.fromJson((file.content as { noise?: unknown })?.noise), [file.content])

    useEffect(() => () => {
        session.current?.queue.destroy()
        session.current = null
    }, [file.content, contextFiles])

    const onDraw = useCallback<CanvasVisualizerProps['onDraw']>((image, view, onError, repaint) => {
        const { width, height, data } = image
        const { tiles, xs, ys, zs, clipped } = planTerrain(width, height, view, noise)
        setNotice(clipped ? `Showing ${tiles.size} center chunks. Zoom in to see more detail.` : '')

        if (session.current?.setup.seed !== view.seed ||
            session.current.setup.settings !== file.content ||
            session.current.setup.contextFiles !== contextFiles) {
            session.current?.queue.destroy()
            const setup = { settings: file.content, contextFiles, seed: view.seed, vanilla: vanillaCache }
            const worker = new Worker(new URL('../lib/terrain.worker.ts', import.meta.url), { type: 'module' })
            session.current = { setup, queue: new TerrainQueue(worker, chunkLimit(noise.height)), tiles }
            worker.postMessage(setup)
        }
        session.current.tiles = tiles

        // Paint outside-world rows as air and unsampled margins in a neutral color.
        const colorAt = (offset: number, rgb: number[]) => {
            data[offset] = rgb[0]
            data[offset + 1] = rgb[1]
            data[offset + 2] = rgb[2]
            data[offset + 3] = 255
        }
        for (let y = 0; y < height; y++) {
            const outside = ys[y] < noise.minY || ys[y] >= noise.minY + noise.height
            if (!outside && !clipped) continue
            const color = outside ? BlockColors['minecraft:air'] : [35, 40, 50]
            for (let x = 0; x < width; x++) colorAt((y * width + x) * 4, color)
        }

        let initial = true
        const cancel = session.current.queue.draw(tiles, (tile, chunk) => {
            for (let y = tile.y; y < tile.y + tile.height; y++) {
                for (let x = tile.x; x < tile.x + tile.width; x++) {
                    const offset = (y * width + x) * 4
                    if (chunk) {
                        const name = blockName(chunk, xs[x], ys[y] - noise.minY, zs[y])
                        colorAt(offset, BlockColors[name] ?? [255, 0, 255])
                    } else {
                        const check = (Math.floor(x / 4) + Math.floor(y / 4)) % 2 === 0
                        colorAt(offset, check ? [230, 230, 230] : [200, 200, 200])
                    }
                }
            }
            if (!initial) repaint(tile.x, tile.y, tile.width, tile.height)
        }, onError)
        initial = false
        return cancel
    }, [file.content, contextFiles, noise])

    const renderTooltip = (view: ViewState, worldX: number, worldY: number, worldZ: number) => {
        const x = Math.floor(worldX)
        const y = Math.floor(view.viewMode === 'top' ? view.yLevel : worldY)
        const z = Math.floor(view.viewMode === 'side' ? view.zLevel : worldZ)
        const key = `${Math.floor(x / 16)},${Math.floor(z / 16)}`
        const current = session.current
        let name = 'Loading chunk…'
        if (y < noise.minY || y >= noise.minY + noise.height) name = 'minecraft:air'
        else if (current?.setup.seed === view.seed) {
            const chunk = current.queue.cache.get(key)
            if (!current.tiles.has(key)) name = 'Zoom in to sample'
            else if (chunk) name = blockName(chunk, x, y - noise.minY, z)
        }
        return (
            <>
                x: {x} y: {y} z: {z}
                <br/>
                Block: <strong>{name}</strong>
            </>
        )
    }

    return (
        <CanvasVisualizer
            file={file}
            contextFiles={contextFiles}
            parseError={registry === 'worldgen/noise_settings' ? null : `Unsupported registry for terrain: ${registry}`}
            notice={notice}
            onDraw={onDraw}
            renderTooltip={renderTooltip}
            initialViewMode="side"
        />
    )
}
