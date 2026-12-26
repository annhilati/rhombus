import './deepslate-patch'
import { DensityFunction } from 'deepslate'
import { registerAll } from 'deepslate-worldgen-mods'
import type { RhombusExtensionAPI } from '../types'

// Use the same built-in and mod parsers on the main thread and in terrain workers.
export const densityFunctions: RhombusExtensionAPI['densityFunctions'] = new Map()
registerAll(densityFunctions)

const originalFromJson = DensityFunction.fromJson
DensityFunction.fromJson = function (obj: any, inputParser?: any) {
  const parser = typeof inputParser === 'function' ? inputParser : DensityFunction.fromJson
  const type = obj?.type?.replace(/^minecraft:/, '')
  const handler = type && densityFunctions.get(type)
  return handler ? handler(obj, parser) : originalFromJson.call(this, obj, parser)
}
