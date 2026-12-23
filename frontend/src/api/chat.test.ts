// @vitest-environment node
import { afterEach, expect, test, vi } from 'vitest'
import { httpTransport } from './api'

const question = [{ role: 'user' as const, content: 'hi' }]
const frame = (data: object) => `event: x\ndata: ${JSON.stringify(data)}\n\n`
const text = (value: string) => frame({ type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: value } })

/** Sent in pieces of 7 bytes, so lines and letters are cut apart. */
function answer(body: string, status = 200) {
  const bytes = new TextEncoder().encode(body)
  vi.stubGlobal('fetch', async () => new Response(new ReadableStream({
    start(controller) {
      for (let at = 0; at < bytes.length; at += 7) controller.enqueue(bytes.slice(at, at + 7))
      controller.close()
    },
  }), { status }))
  const parts: string[] = [], progress = vi.fn()
  return { parts, progress, done: httpTransport().chat('freemodels-light', question, (part) => parts.push(part), progress) }
}
afterEach(() => vi.unstubAllGlobals())

test('a streamed answer gives its text in order and its progress', async () => {
  const route = { type: 'route', route: { router: 'omniroute', model_id: 'm' }, failed: [] }
  const { parts, progress, done } = answer(frame({ type: 'message_start' }) + frame({ type: 'ping' }) + text('Héllo ') + text('🙂')
    + frame(route) + frame({ type: 'message_stop' }))
  await done
  expect(progress).toHaveBeenCalledExactlyOnceWith(route)
  expect(parts).toEqual(['Héllo ', '🙂'])
})

test('an error before, inside or instead of the end of the stream is reported', async () => {
  await expect(answer(JSON.stringify({ error: { message: 'No route.' } }), 503).done).rejects.toThrow('No route.')
  await expect(answer(text('a') + frame({ type: 'error', error: { message: 'Limit reached.' } })).done).rejects.toThrow('Limit reached.')
  await expect(answer(text('a')).done).rejects.toThrow('The answer broke off.')
})
