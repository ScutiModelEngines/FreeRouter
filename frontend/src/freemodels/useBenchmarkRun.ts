import { computed, onUnmounted, ref, shallowRef } from 'vue'
import { ApiError, UnauthorizedError } from '../api/api'
import type { BenchmarkSnapshot, Transport } from '../api/api'
import { errorText } from '../dashboard/util'

const POLL_MS = 1000
// Kept so a run is still shown, and can be cancelled, after leaving the page.
const RUN_KEY = 'freerouter.benchmark-run'

export function useBenchmarkRun(api: Transport, onFinished: () => void) {
  const runId = ref(sessionStorage.getItem(RUN_KEY))
  const snapshot = shallowRef<BenchmarkSnapshot | null>(null)
  const error = ref('')
  const checking = ref(true)
  const cancelBusy = ref(false)
  const running = computed(() => runId.value !== null && (snapshot.value?.state ?? 'running') === 'running')
  let timer: ReturnType<typeof setTimeout> | undefined
  let controller: AbortController | undefined
  let disposed = false
  let sawRunning = false

  function stop() {
    clearTimeout(timer)
    controller?.abort()
  }

  function apply(next: BenchmarkSnapshot) {
    const prev = snapshot.value
    if (next.results_from !== undefined && next.results_from > 0 && prev && prev.id === next.id) {
      const before = prev.results ?? []
      if (before.length >= next.results_from) {
        next = { ...next, results: [...before.slice(0, next.results_from), ...(next.results ?? [])] }
      }
    }
    snapshot.value = next
    if (next.state === 'running') sawRunning = true
    else if (sawRunning) {
      sawRunning = false
      onFinished()
    }
  }

  async function poll(discover = false) {
    if (disposed || (!discover && !runId.value)) return
    const own = controller = new AbortController()
    let lookupId: string | null = null
    try {
      const active = discover ? await api.getActiveFreeModelsBenchmark(own.signal) : null
      if (own.signal.aborted) return
      if (active?.id) remember(active.id)
      lookupId = runId.value
      const since = lookupId && snapshot.value?.id === lookupId ? snapshot.value.results?.length ?? 0 : 0
      const next = active ?? (lookupId ? await api.getFreeModelsBenchmark(lookupId, own.signal, since) : null)
      if (own.signal.aborted) return
      error.value = ''
      if (next) apply(next)
    } catch (failure) {
      if (own.signal.aborted || failure instanceof UnauthorizedError) return
      error.value = errorText(failure)
      if (lookupId && failure instanceof ApiError && failure.status === 404) {
        sessionStorage.removeItem(RUN_KEY)
        runId.value = null
        return
      }
    } finally {
      if (discover) checking.value = false
    }
    if (running.value) timer = setTimeout(poll, POLL_MS)
  }

  async function start(previewId: string) {
    try {
      follow((await api.startFreeModelsBenchmark(previewId)).id, null)
    } catch (failure) {
      if (!(failure instanceof ApiError) || failure.status !== 409) throw failure
      const active = await api.getActiveFreeModelsBenchmark().catch(() => null)
      if (!active?.id) throw failure
      follow(active.id, active)
    }
  }

  /** Test the routes a stopped run still misses. */
  async function resume(id: string) {
    follow(id, await api.continueFreeModelsBenchmark(id))
  }

  function remember(id: string) {
    sessionStorage.setItem(RUN_KEY, id)
    runId.value = id
  }

  function follow(id: string, first: BenchmarkSnapshot | null) {
    stop()
    checking.value = false
    remember(id)
    snapshot.value = first
    error.value = ''
    sawRunning = true
    void poll()
  }

  async function cancel() {
    if (!runId.value) return
    cancelBusy.value = true
    error.value = ''
    try {
      const next = await api.cancelFreeModelsBenchmark(runId.value)
      if (disposed) return
      stop()
      apply(next)
      if (next.state === 'running') void poll()
    } finally {
      cancelBusy.value = false
    }
  }

  void poll(true)
  onUnmounted(() => {
    disposed = true
    stop()
  })
  return { runId, snapshot, error, running, checking, cancelBusy, start, resume, cancel }
}
