import assert from 'node:assert/strict'
import { setImmediate } from 'node:timers/promises'
import { test } from 'node:test'
import { fetchFilesFromService, watchPreview } from '../src/lib/api.ts'

const endpoint = 'http://localhost:8111/'
const payload = revision => ({ revision, latest_data: [], last_error: null })
const response = body => ({ ok: true, json: async () => body })

test('the client reports failed builds, including an empty first build', async t => {
  const body = { ...payload(1), last_error: 'Build failed', stale: true }
  t.mock.method(globalThis, 'fetch', async () => response(body))
  assert.deepEqual(await fetchFilesFromService(endpoint), {
    revision: 1, files: [], error: 'Build failed'
  })

  body.latest_data.push({
    registry: 'worldgen/density_function', id: 'demo:input', language: 'json', content: '2'
  })
  const stale = await fetchFilesFromService(endpoint)
  assert.equal(stale.error, 'Build failed')
  assert.equal(stale.files[0].content, 2)
  body.latest_data[0].content = '{'
  await assert.rejects(fetchFilesFromService(endpoint), /demo:input/)
})

test('coalesce notifications, skip older responses and cancel on endpoint change', async t => {
  const requests = []
  const snapshots = []
  const errors = []
  const connections = []
  let events
  const original = globalThis.EventSource
  globalThis.EventSource = class {
    constructor(url) {
      assert.equal(url, endpoint + 'events')
      events = this
    }
    update(id) { this.onmessage({ data: 'update', lastEventId: String(id) }) }
    close() { this.closed = true }
  }
  t.after(() => { globalThis.EventSource = original })
  t.mock.method(globalThis, 'fetch', (url, { signal }) => new Promise(resolve => {
    assert.equal(url, endpoint + 'data')
    requests.push({ signal, reply: id => resolve(response(payload(id))) })
  }))

  const start = () => watchPreview(
    endpoint, value => snapshots.push(value.revision), e => errors.push(e), c => connections.push(c)
  )
  start()() // Development mode mount and immediate cleanup.
  const stop = start()
  await setImmediate()
  events.update(1)
  requests[0].reply(1)
  await setImmediate()
  events.onerror()
  events.onopen()
  assert.deepEqual(connections, [false, true])
  events.update(1)
  assert.equal(requests.length, 1)
  assert.deepEqual(snapshots, [1])

  events.update(2)
  events.update(3)
  events.update(4)
  assert.equal(requests.length, 2)
  requests[1].reply(2)
  await setImmediate()
  assert.deepEqual(snapshots, [1])
  requests[2].reply(4)
  await setImmediate()
  events.update(3)
  assert.equal(requests.length, 3)
  assert.deepEqual(snapshots, [1, 4])

  events.update(5)
  stop()
  assert.equal(events.closed, true)
  assert.equal(requests[3].signal.aborted, true)
  requests[3].reply(5)
  await setImmediate()
  assert.deepEqual(snapshots, [1, 4])
  assert.deepEqual(errors, [])
})
