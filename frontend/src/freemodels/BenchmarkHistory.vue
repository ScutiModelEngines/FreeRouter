<script setup lang="ts">
import { computed, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { BenchmarkSnapshot, BenchmarkSummary } from '../api/api'
import { errorText, useApi, usePoll, when } from '../dashboard/util'
import { press } from '../ui/usePress'
import Icon from '../ui/Icon.vue'
import AutoProbe from './AutoProbe.vue'
import RunResults from './RunResults.vue'
import RetryButton from '../ui/RetryButton.vue'

const STATES: Record<string, string> = { completed: 'Completed', cancelled: 'Cancelled', failed: 'Stopped by an error' }

/** `resume` continues a stopped run on the Results page. */
const props = defineProps<{ running: boolean; resume: (id: string) => Promise<void> }>()
const api = useApi()
const router = useRouter()
const continueButton = ref<HTMLButtonElement>()
const continueLabel = ref<HTMLSpanElement>()
const route = useRoute()
const { data: runs, error, restart } = usePoll((signal) => api.listFreeModelsBenchmarks(signal), 30_000)

const selected = computed(() => String(route.query.run ?? ''))
const snapshot = shallowRef<BenchmarkSnapshot | null>(null)
const runError = ref('')
let controller: AbortController | undefined

async function open(id: string) {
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

async function continueRun(id: string, button: HTMLButtonElement, label?: HTMLElement) {
  runError.value = ''
  const result = await press(button, () => props.resume(id), { lazy: true, loading: 'Continuing', done: label && 'Continued', tip: 'Continued', label })
  if (!result) return
  if (result.ok) await router.push('/benchmark/results')
  else runError.value = errorText(result.error)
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
          <p class="small muted">The last 100 finished runs. Select one to see its results.</p>
        </div>
      </header>
      <p v-if="runError" class="small error" role="alert">{{ runError }}</p>
      <p v-if="error" class="small error" role="alert">{{ error }} <RetryButton :retry="restart" /></p>
      <p v-else-if="!runs" class="row small muted" role="status"><span class="spinner" /> Loading…</p>
      <p v-if="runs && !runs.length" class="small muted">No finished benchmark yet.</p>
      <div v-else-if="runs" class="table-wrap bench-table small" role="region" aria-label="Past benchmarks" tabindex="0">
        <table>
          <thead><tr><th scope="col">Started</th><th scope="col">Status</th><th scope="col">Tested</th><th scope="col">Passed</th><th scope="col">Failed</th><th scope="col">Requests</th><th scope="col">Duration</th></tr></thead>
          <tbody>
            <tr v-for="run in runs" :key="run.id" class="bench-link-row">
              <td><RouterLink :to="{ path: '/benchmark/history', query: { run: run.id } }">{{ when(run.started_at) }}</RouterLink></td>
              <td>
                <span class="row">{{ STATES[run.state] ?? run.state }}
                  <button v-if="run.can_continue" class="icon-button bench-row-continue" type="button" aria-label="Continue run" :disabled="running"
                    :title="running ? 'A run is already active' : 'Continue run'" @click="continueRun(run.id, $event.currentTarget as HTMLButtonElement)"><Icon name="play" /></button>
                </span>
              </td>
              <td>{{ run.tested }} of {{ run.planned_routes }}</td>
              <td class="positive">{{ run.passed }}</td>
              <td :class="{ error: run.failed }">{{ run.failed }}</td>
              <td>{{ run.attempted }}</td>
              <td>{{ duration(run) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
    <AutoProbe />
  </template>
</template>
