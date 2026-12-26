import type { RhombusContextFile } from '../types'

export interface PreviewSnapshot {
  revision: number | null
  files: RhombusContextFile[]
  error: string | null
}

/**
 * Formats the given base endpoint URL into the events endpoint URL for Server-Sent Events.
 */
export function getEventsEndpoint(endpoint: string): string {
  return `${endpoint.replace(/\/+$/, '')}/events`
}

/**
 * Fetches the latest JSON context files from the given backend endpoint.
 * Throws an error if the request fails or the payload is malformed.
 */
export async function fetchFilesFromService(endpoint: string, signal?: AbortSignal): Promise<PreviewSnapshot> {
  const url = `${endpoint.replace(/\/+$/, '')}/data`
  const response = await fetch(url, {
    signal,
    cache: 'no-store',
    headers: {
      Accept: 'application/json',
    },
  })

  if (!response.ok) {
    throw new Error(`Endpoint ${endpoint} replied with ${response.status} ${response.statusText}`)
  }

  const payload = (await response.json()) as unknown
  if (!payload || typeof payload !== 'object' ||
      !('latest_data' in payload) || !Array.isArray(payload.latest_data)) {
    throw new Error('The endpoint must return an object with a "latest_data" array.')
  }
  const revision = 'revision' in payload ? payload.revision : null
  if (revision !== null && (typeof revision !== 'number' || !Number.isSafeInteger(revision) || revision < 0)) {
    throw new Error('The snapshot revision must be a non-negative integer.')
  }
  const error = 'last_error' in payload ? payload.last_error : null
  if (error !== null && typeof error !== 'string') {
    throw new Error('The snapshot error must be a string or null.')
  }

  const files = payload.latest_data.map((entry, index) => {
    if (!entry || typeof entry !== 'object') {
      throw new Error(`File entry at index ${index} is not an object.`)
    }

    const file = entry as Record<string, unknown>
    const registry = file.registry
    const id = file.id
    const content = file.content
    const language = file.language

    let parsedContent = content
    if (typeof content === 'string' && (language === 'json' || !language)) {
      try {
        parsedContent = JSON.parse(content)
      } catch {
        throw new Error(`Invalid JSON for ${registry}/${id}.`)
      }
    }

    if (typeof registry !== 'string' || typeof id !== 'string' ||
        typeof language !== 'string' || !('content' in file)) {
      throw new Error(`Missing or invalid file fields at index ${index}.`)
    }

    return {
      registry,
      id,
      content: parsedContent,
      language,
    }
  })

  return { files, revision, error: error || ('stale' in payload && payload.stale ? 'The last build failed.' : null) }
}

/** Serialize reads, coalescing update events that are covered by an in-flight response. */
export function watchPreview(
  endpoint: string,
  onSnapshot: (snapshot: PreviewSnapshot) => void,
  onError: (message: string) => void,
  onConnectionChange: (connected: boolean) => void,
): () => void {
  const controller = new AbortController()
  const { signal } = controller
  let applied = -1
  let requested = -1
  let loading = false
  let pending = false
  let events: EventSource | undefined

  async function refresh(id?: string) {
    if (signal.aborted) return
    if (id && Number.isSafeInteger(Number(id))) {
      if (Number(id) <= applied) return
      requested = Math.max(requested, Number(id))
    }

    pending = true
    if (loading) return
    loading = true
    while (pending && !signal.aborted) {
      pending = false
      try {
        const snapshot = await fetchFilesFromService(endpoint, signal)
        if (signal.aborted) return
        if (snapshot.revision !== null) {
          if (snapshot.revision < requested || snapshot.revision < applied) {
            if (pending) continue
            throw new Error('The preview returned an outdated revision.')
          }
          applied = snapshot.revision
          pending = false
        }
        onSnapshot(snapshot)
      } catch (error) {
        if (!signal.aborted) onError(error instanceof Error ? error.message : String(error))
      }
    }
    loading = false
  }

  // React development mode tears down the first subscription before this callback runs.
  queueMicrotask(() => {
    if (signal.aborted) return
    void refresh()
    try {
      events = new EventSource(getEventsEndpoint(endpoint))
      events.onopen = () => { if (!signal.aborted) onConnectionChange(true) }
      events.onerror = () => { if (!signal.aborted) onConnectionChange(false) }
      events.onmessage = event => {
        if (event.data === 'update') void refresh(event.lastEventId)
      }
    } catch {
      onConnectionChange(false)
    }
  })

  return () => {
    controller.abort()
    events?.close()
  }
}
