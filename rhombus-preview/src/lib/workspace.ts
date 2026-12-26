import type { Model, TabNode } from 'flexlayout-react'
import type { RhombusContextFile } from '../types'
import { fileKey, normalizeRegistryName } from './registry'

export function activeDensityKey(files: RhombusContextFile[], key: string | null) {
  const file = files.find(file => fileKey(file) === key)
  return file && normalizeRegistryName(file.registry) === 'worldgen/density_function' ? key : null
}

/** Split or dragged tabs can have generated node IDs. The config owns the file key. */
export function activeFileKey(model: Model): string | null {
  const tabset = model.getActiveTabset() ?? model.getFirstTabSet()
  const tab = tabset?.getSelectedNode() as TabNode | undefined
  return tab?.getConfig()?.fileKey ?? null
}
