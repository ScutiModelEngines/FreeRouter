import { inject, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { transportKey, UnauthorizedError } from '../api/api'
import type { Client } from '../api/api'
import { ROUTER_LABELS } from '../lib/freemodels-ui'

export const useApi = () => inject(transportKey)!

/** Empty for an aborted request and for a lost session, which the app handles itself. */
export function errorText(error: unknown): string {
  if (error instanceof UnauthorizedError) return ''
  if (error instanceof DOMException && error.name === 'AbortError') return ''
  return error instanceof Error ? error.message : 'Something went wrong.'
}

export const isProviderId = (id: string) => Object.prototype.hasOwnProperty.call(ROUTER_LABELS, id)
export const providerLabel = (id: string) => isProviderId(id) ? ROUTER_LABELS[id] : id

/** In the order the server lists them, so the dashboard can draw its tiles before the first answer. */
export const PROVIDER_IDS = ['freellmapi', 'omniroute', 'freeclaudecode', 'openllm']

export const count = (value: number | null | undefined) => value == null ? 'No data' : String(value)
export const percent = (value: number | null | undefined) => value == null ? 'No data' : Math.round(value * 100) + '%'
export const millis = (value: number | null | undefined) => value == null ? 'No data' : Math.round(value) + ' ms'
export const when = (seconds: number | null | undefined, never = 'No data') =>
  seconds == null ? never : new Date(seconds * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })

const relativeFormat = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' })
/** "2 minutes ago", "in 29 days". */
export function relative(seconds: number, now = Date.now() / 1000): string {
  const delta = seconds - now
  const [size, unit] = ([[86400, 'day'], [3600, 'hour'], [60, 'minute']] as const).find(([length]) => Math.abs(delta) >= length) ?? [1, 'second']
  return relativeFormat.format(Math.trunc(delta / size), unit)
}

const SOON = 7 * 86400
export function keyState(client: Client, now = Date.now() / 1000): { text: string; tone: 'ok' | 'idle' | 'soon' | 'expired' } {
  if (client.expires && client.expires <= now) return { text: 'Expired', tone: 'expired' }
  if (client.expires && client.expires - now < SOON) return { text: 'Expires soon', tone: 'soon' }
  return client.last_used ? { text: 'Active', tone: 'ok' } : { text: 'Not used yet', tone: 'idle' }
}

export const health = (healthy: boolean | null) =>
  healthy === null ? { text: 'Not checked', dot: '' } : healthy ? { text: 'Healthy', dot: 'ok' } : { text: 'Down', dot: 'fail' }

/** Loads on mount and, with `every`, again while the tab is visible. One request at a time; a failure keeps the old data. */
export function usePoll<T>(load: (signal: AbortSignal) => Promise<T>, every = 0) {
  const data = shallowRef<T>()
  const error = ref('')
  let controller: AbortController | undefined
  let timer: ReturnType<typeof setTimeout> | undefined

  async function refresh(): Promise<void> {
    if (controller) return
    clearTimeout(timer)
    const mine = controller = new AbortController()
    try {
      const value = await load(mine.signal)
      if (mine.signal.aborted) return
      data.value = value
      error.value = ''
    } catch (caught) {
      if (!mine.signal.aborted) error.value = errorText(caught)
    } finally {
      if (controller === mine) {
        controller = undefined
        if (every && !document.hidden) timer = setTimeout(refresh, every)
      }
    }
  }
  function stop() {
    clearTimeout(timer)
    controller?.abort()
    controller = undefined
  }
  /** Drops a request in flight, whose answer may be from before a change. */
  async function restart(): Promise<boolean> {
    stop()
    await refresh()
    return !error.value
  }
  function visibility() {
    if (document.hidden) clearTimeout(timer)
    else void refresh()
  }

  onMounted(() => {
    if (every) document.addEventListener('visibilitychange', visibility)
    void refresh()
  })
  onBeforeUnmount(() => {
    document.removeEventListener('visibilitychange', visibility)
    stop()
  })
  return { data, error, restart }
}
