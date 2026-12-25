import { onUnmounted, ref, shallowRef } from 'vue'
import type { FreeModels, Transport } from '../api/api'
import { errorText } from '../dashboard/util'

// The last status is kept in this browser so a page shows it at once while the fresh one loads.
const STATUS_KEY = 'freerouter.models'

function saved(): FreeModels | null {
  try { return JSON.parse(localStorage.getItem(STATUS_KEY) ?? 'null') } catch { return null }
}

function save(status: FreeModels) {
  // Some browsers have no room for the thousands of candidates, which only Benchmark needs.
  for (const value of [status, { ...status, candidates: [] }]) {
    try { return localStorage.setItem(STATUS_KEY, JSON.stringify(value)) } catch { /* full or blocked */ }
  }
}

export function useStatus(api: Transport) {
  const data = shallowRef<FreeModels | null>(saved())
  const error = ref('')
  const loading = ref(false)
  let controller: AbortController | undefined
  let disabledToo = false

  async function load(includeDisabled = disabledToo) {
    disabledToo = includeDisabled
    controller?.abort()
    const own = controller = new AbortController()
    loading.value = true
    try {
      if (!data.value) {
        const last = await api.getFreeModels(includeDisabled, own.signal, true).catch(() => null) // the fresh load reports a failure
        if (own.signal.aborted) return
        data.value = last
      }
      const next = await api.getFreeModels(includeDisabled, own.signal)
      if (own.signal.aborted) return
      data.value = next
      error.value = ''
      save(next)
    } catch (failure) {
      if (!own.signal.aborted) error.value = errorText(failure)
    } finally {
      if (controller === own) loading.value = false
    }
  }

  /** For press(): a failed load shows as a failed button. */
  async function reload(includeDisabled?: boolean) {
    await load(includeDisabled)
    if (error.value) throw new Error(error.value)
  }

  async function retry() {
    await load()
    return !error.value
  }

  onUnmounted(() => controller?.abort())
  return { data, error, loading, load, reload, retry }
}
