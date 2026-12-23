import { computed, onUnmounted, ref, shallowRef } from 'vue'
import { ApiError, UnauthorizedError } from '../api/api'
import type { BenchmarkSnapshot, Transport } from '../api/api'
import { errorText } from './constants'

const POLL_MS = 1000
// Kept so a run is still shown, and can be cancelled, after leaving the page.
const RUN_KEY = 'freerouter.benchmark-run'

export function useBenchmarkRun(api: Transport, onFinished: () => void) {
  const runId = ref(sessionStorage.getItem(RUN_KEY))
  const snapshot = shallowRef<BenchmarkSnapshot | null>(null)
  const error = ref('')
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
    snapshot.value = next
    if (next.state === 'running') sawRunning = true
    else if (sawRunning) {
      sawRunning = false
      onFinished()
    }
  }

  async function poll() {
    if (disposed || !runId.value) return
    const own = controller = new AbortController()
    try {
      const next = await api.getFreeModelsBenchmark(runId.value, own.signal)
      if (own.signal.aborted) return
      error.value = ''
      apply(next)
    } catch (failure) {
      if (own.signal.aborted || failure instanceof UnauthorizedError) return
      error.value = errorText(failure)
      if (failure instanceof ApiError && failure.status === 404) {
        sessionStorage.removeItem(RUN_KEY)
        runId.value = null
        return
      }
    }
    if (running.value) timer = setTimeout(poll, POLL_MS)
  }

  async function start(previewId: string) {
    follow((await api.startFreeModelsBenchmark(previewId)).id, null)
  }

  /** Test the routes a stopped run still misses. */
  async function resume(id: string) {
    follow(id, await api.continueFreeModelsBenchmark(id))
  }

  function follow(id: string, first: BenchmarkSnapshot | null) {
    sessionStorage.setItem(RUN_KEY, id)
    stop()
    runId.value = id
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

  void poll()
  onUnmounted(() => {
    disposed = true
    stop()
  })
  return { runId, snapshot, error, running, cancelBusy, start, resume, cancel }
}
