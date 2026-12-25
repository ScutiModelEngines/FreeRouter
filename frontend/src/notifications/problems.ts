import { computed, onScopeDispose, reactive, toValue, watch } from 'vue'
import type { MaybeRefOrGetter } from 'vue'

interface Source { text: string; stale: boolean; retry?: () => Promise<boolean> }
/** One message, also when several parts of a page fail for the same reason. */
export interface Problem { text: string; stale: boolean; closed: boolean; retry?: () => Promise<boolean> }

const sources = reactive(new Map<symbol, Source>())
const closed = reactive(new Set<string>())

export const problems = computed<Problem[]>(() => {
  const all = [...sources.values()]
  return [...new Set(all.map((source) => source.text))].map((text) => {
    const same = all.filter((source) => source.text === text)
    const retries = same.flatMap((source) => source.retry ?? [])
    return {
      text, closed: closed.has(text), stale: same.every((source) => source.stale),
      retry: retries.length ? async () => (await Promise.all(retries.map((retry) => retry()))).every(Boolean) : undefined,
    }
  })
})

/** Only hides the message. It stays under the bell until the problem is over. */
export function closeProblem(text: string) { closed.add(text) }

function put(key: symbol, source?: Source) {
  if (source) sources.set(key, source)
  else sources.delete(key)
  const left = new Set([...sources.values()].map((item) => item.text))
  for (const text of closed) if (!left.has(text)) closed.delete(text)
}

/** Shows `error` as a notification while it has text. `stale`: older data is still on the page. */
export function useProblem(error: MaybeRefOrGetter<string>, retry?: () => Promise<boolean>, stale: () => boolean = () => false) {
  const key = Symbol()
  watch(() => [toValue(error), stale()] as const, ([text, old]) => put(key, text ? { text, stale: old, retry } : undefined), { immediate: true })
  onScopeDispose(() => put(key))
}
