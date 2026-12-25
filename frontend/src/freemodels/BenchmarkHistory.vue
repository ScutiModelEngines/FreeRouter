<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { RouteLocationRaw } from 'vue-router'
import type { BenchmarkSnapshot, BenchmarkSummary } from '../api/api'
import { errorText, useApi, usePoll, when } from '../dashboard/util'
import { press } from '../ui/usePress'
import DataTable from '../ui/DataTable.vue'
import type { Column, RowAction } from '../ui/columns'
import AutoProbe from './AutoProbe.vue'
import RunResults from './RunResults.vue'
import { useProblem } from '../notifications/problems'

const STATES: Record<string, string> = { completed: 'Completed', cancelled: 'Cancelled', failed: 'Stopped by an error' }

/** `resume` continues a stopped run on the Results page. */
const props = defineProps<{ running: boolean; resume: (id: string) => Promise<void> }>()
const api = useApi()
const router = useRouter()
const continueButton = ref<HTMLButtonElement>()
const continueLabel = ref<HTMLSpanElement>()
const route = useRoute()
const { data: runs, error, restart } = usePoll((signal) => api.listFreeModelsBenchmarks(signal), 30_000)
useProblem(error, restart, () => !!runs.value)

const selected = computed(() => String(route.query.run ?? ''))
const snapshot = shallowRef<BenchmarkSnapshot | null>(null)
const runError = ref('')
let controller: AbortController | undefined

async function open(id: string) {
  if (id && snapshot.value?.id === id) return
  controller?.abort()
  snapshot.value = null
  runError.value = ''
  if (!id) return
  const own = controller = new AbortController()
  try {
    const found = await api.getFreeModelsBenchmark(id, own.signal)
    if (!own.signal.aborted) snapshot.value = found
  } catch (failure) {
    if (!own.signal.aborted) runError.value = errorText(failure)
  }
}
watch(selected, open, { immediate: true })
onUnmounted(() => controller?.abort())

async function continueRun(id: string, button: HTMLElement, label?: HTMLElement) {
  runError.value = ''
  const result = await press(button, async () => { await props.resume(id); await go('/benchmark/results') }, { lazy: true, loading: 'Continuing', done: label && 'Continued', tip: 'Continued', label })
  if (result && !result.ok) runError.value = errorText(result.error)
}

/** Ends when the next page is on screen, so the pressed button shows loading until then. */
async function go(to: RouteLocationRaw) {
  await router.push(to)
  await nextTick()
}

/** Another row was pressed, or the page was left. */
class Stopped extends Error {}

async function showResults(id: string, button: HTMLElement) {
  const result = await press(button, async () => {
    controller?.abort()
    const own = controller = new AbortController()
    runError.value = ''
    try {
      const found = await api.getFreeModelsBenchmark(id, own.signal)
      own.signal.throwIfAborted()
      snapshot.value = found
    } catch (error) {
      throw own.signal.aborted ? new Stopped('Stopped') : new Error(errorText(error))
    }
    await go({ path: '/benchmark/history', query: { run: id } })
  }, { lazy: true, loading: 'Loading' })
  if (result && !result.ok && !(result.error instanceof Stopped)) runError.value = errorText(result.error)
}

const COLUMNS: Column<BenchmarkSummary>[] = [
  { id: 'started', label: 'Started', width: 120, text: (run) => when(run.started_at) },
  { id: 'status', label: 'Status', width: 110, text: (run) => STATES[run.state] ?? run.state },
  { id: 'passed', label: 'Passed', width: 80, text: (run) => run.passed },
  { id: 'failed', label: 'Failed', width: 80, text: (run) => run.failed },
  { id: 'tested', label: 'Tested', width: 110, text: (run) => `${run.tested} of ${run.planned_routes}` },
  { id: 'duration', label: 'Duration', width: 120, text: duration },
  { id: 'requests', label: 'Requests', width: 90, text: (run) => run.attempted },
]
function actions(run: BenchmarkSummary): RowAction[] {
  const results: RowAction = { id: 'results', label: 'See results', icon: 'table', primary: true, run: (button) => showResults(run.id, button) }
  // Results stay last: every row has them, so their icons line up.
  return run.can_continue ? [{ id: 'continue', label: 'Continue run', icon: 'play', primary: true, disabled: props.running,
    hint: props.running ? 'A run is already active' : undefined, run: (button) => continueRun(run.id, button) }, results] : [results]
}

function duration(run: BenchmarkSummary): string {
  const seconds = Math.round(run.finished_at - run.started_at - (run.paused_s ?? 0))
  const minutes = Math.floor(seconds / 60)
  if (minutes >= 60) return `${Math.floor(minutes / 60)} h ${minutes % 60} min`
  return minutes ? `${minutes} min ${seconds % 60} s` : `${seconds} s`
}
</script>

<template>
  <template v-if="selected">
    <RunResults :title="snapshot ? `Benchmark of ${when(snapshot.started_at)}` : 'Past benchmark'" :snapshot="snapshot" :waiting="false" :error="runError">
      <div class="row wrap">
        <button v-if="snapshot?.can_continue" ref="continueButton" class="primary" type="button" :disabled="running"
          :title="running ? 'A run is already active' : 'Test the remaining routes'" @click="continueRun(selected, continueButton!, continueLabel)"><span ref="continueLabel">Continue run</span></button>
        <RouterLink class="secondary" to="/benchmark/history">Back to history</RouterLink>
      </div>
      <template #empty><span class="row"><span class="spinner" /> Loading…</span></template>
    </RunResults>
  </template>
  <template v-else>
    <section class="bench-panel" aria-labelledby="bench-past-title">
      <header class="bench-head">
        <div>
          <h3 id="bench-past-title">Past benchmarks</h3>
          <p class="small muted">The last 100 finished runs. Select one to see its details.</p>
        </div>
      </header>
      <p v-if="runError" class="small error" role="alert">{{ runError }}</p>
      <p v-if="error && !runs" class="small muted">Not loaded.</p>
      <p v-else-if="!runs" class="row small muted" role="status"><span class="spinner" /> Loading…</p>
      <p v-if="runs && !runs.length" class="small muted">No finished benchmark yet.</p>
      <DataTable v-else-if="runs" class="bench-table small" label="Past benchmarks" :columns="COLUMNS" :rows="runs" :row-key="(run) => run.id" :actions="actions">
        <template #passed="{ row }"><span class="positive">{{ row.passed }}</span></template>
        <template #failed="{ row }"><span :class="{ error: row.failed }">{{ row.failed }}</span></template>
      </DataTable>
    </section>
    <AutoProbe />
  </template>
</template>
