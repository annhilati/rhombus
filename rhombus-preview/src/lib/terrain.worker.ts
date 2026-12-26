import './densityFunctions'
import {
    Chunk, ChunkPos, FixedBiomeSource, Identifier, NoiseChunkGenerator, NoiseGeneratorSettings, RandomState,
    type BlockState,
} from 'deepslate'
import { loadDeepslateRuntime, setVanillaCache } from './deepslate'
import type { ChunkPosition, TerrainSetup } from './terrain'

// The main thread sends the configuration once, then requests one visible chunk at a time.
self.onmessage = ({ data }: MessageEvent<TerrainSetup>) => {
    setVanillaCache(data.vanilla)
    loadDeepslateRuntime().registerFiles(data.contextFiles)
    const settings = NoiseGeneratorSettings.fromJson(data.settings)
    const { minY, height } = settings.noise
    const seed = data.seed
    const biome = Identifier.create('plains')
    const generator = new NoiseChunkGenerator(new FixedBiomeSource(biome), settings)

    self.onmessage = ({ data: { cx, cz } }: MessageEvent<ChunkPosition>) => {
        const chunk = new Chunk(minY, height, ChunkPos.create(cx, cz))
        // Interpolated density functions keep a corner cache on RandomState.
        // Release those samples with the chunk instead of retaining the entire pan history.
        generator.buildTerrain(new RandomState(settings, seed), chunk, false, biome)

        // Transfer compact block indices for all slices. Deepslate objects stay in the worker.
        const blocks = new Uint16Array(16 * 16 * height)
        const palette: string[] = []
        const indices = new Map<BlockState, number>()
        let i = 0
        for (let dy = 0; dy < height; dy++) {
            for (let x = 0; x < 16; x++) {
                for (let z = 0; z < 16; z++) {
                    const block = chunk.getBlockState([x, minY + dy, z])
                    let id = indices.get(block)
                    if (id === undefined) {
                        id = palette.length
                        if (id > 65535) throw new Error('Too many distinct block states in one terrain chunk')
                        indices.set(block, id)
                        palette.push(block.getName().toString())
                    }
                    blocks[i++] = id
                }
            }
        }
        self.postMessage({ cx, cz, blocks, palette }, { transfer: [blocks.buffer] })
    }
}
