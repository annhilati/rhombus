import type { RhombusContextFile, RegistrySection } from '../types'

/**
 * Use the path for vanilla registries and keep a mod's namespace in the path.
 */
export function normalizeRegistryName(raw: string): string {
  const lower = raw.trim().toLowerCase()
  
  return lower.replace(/^minecraft:/, '').replace(':', '/')
}

/**
 * Converts a raw registry name into a human-readable title (e.g., "density_function" becomes "DENSITY FUNCTION").
 */
export function prettyRegistryTitle(raw: string): string {
  const normalized = normalizeRegistryName(raw)
  return normalized.replace(/[_/-]/g, ' ').toUpperCase()
}

/**
 * Generates a unique key for a file based on its registry name and ID.
 */
export function fileKey(file: Pick<RhombusContextFile, 'registry' | 'id'>): string {
  return `${normalizeRegistryName(file.registry)}::${file.id}`
}

/** Do not resolve an ambiguous link by the order files happened to arrive in. */
export function editorTarget(files: RhombusContextFile[], id: string, line: string) {
  const field = /^\s*"([^"]+)"\s*:/.exec(line)?.[1]
  if (field && ['type', 'axis', 'mode', 'tiling'].includes(field)) return
  const normalized = id.includes(':') ? id : 'minecraft:' + id
  const matches = files.filter(f => f.id === normalized || f.id === id || f.id === id + '.json')
  if (field === 'noise') return matches.find(f => normalizeRegistryName(f.registry) === 'worldgen/noise')
  if ((!field && matches.length > 1) || (field && ['input', 'left', 'right', 'argument1', 'argument2', 'coordinate', 'when_in_range',
    'when_out_of_range', 'shift_x', 'shift_y', 'shift_z', 'offset_x', 'offset_y', 'offset_z'].includes(field))) {
    return matches.find(f => normalizeRegistryName(f.registry) === 'worldgen/density_function')
  }
  if (matches.length === 1) return matches[0]
}

/**
 * Parses a standard Minecraft file ID (like `"minecraft:my/path/file"`) into its structural components.
 */
export function parseFileId(id: string): { namespace: string; path: string; pathParts: string[]; displayName: string } {
  const trimmed = id.trim()
  const colonIndex = trimmed.indexOf(':')
  const namespace = colonIndex >= 0 ? trimmed.slice(0, colonIndex) || 'minecraft' : 'minecraft'
  const path = colonIndex >= 0 ? trimmed.slice(colonIndex + 1) : trimmed
  const cleaned = path.replace(/\.json$/i, '')
  const pathParts = cleaned.split('/').filter(Boolean)
  const displayName = pathParts.at(-1) ?? (cleaned || namespace)
  return { namespace, path: cleaned, pathParts, displayName }
}

/**
 * Groups a flat array of Rhombus context files into sections categorized and sorted by their registry names.
 */
export function groupByRegistry(files: RhombusContextFile[]): RegistrySection[] {
  const map = new Map<string, RhombusContextFile[]>()

  for (const file of files) {
    const key = normalizeRegistryName(file.registry)
    const bucket = map.get(key)
    if (bucket) bucket.push(file)
    else map.set(key, [file])
  }

  return [...map.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([registry, bucket]) => ({
      registry,
      title: prettyRegistryTitle(registry),
      files: bucket.slice().sort((a, b) => a.id.localeCompare(b.id)),
    }))
}
