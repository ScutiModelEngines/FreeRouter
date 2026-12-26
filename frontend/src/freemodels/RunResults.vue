<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import type { BenchmarkResult, BenchmarkSnapshot } from '../api/api'
import { millis } from '../dashboard/util'
import { benchmarkProgress } from '../lib/freemodels-ui'
import DataTable from '../ui/DataTable.vue'
import type { Column } from '../ui/columns'
import PageNav from '../ui/PageNav.vue'
import { usePages } from '../ui/usePages'
import { routerLabel } from './constants'

const props = defineProps<{ title: string; snapshot: BenchmarkSnapshot | null; waiting: boolean; checking?: boolean; error: string }>()
const id = useId()
const statusLine = ref<HTMLParagraphElement>()

const progress = computed(() => benchmarkProgress(props.snapshot ?? {}))
const results = computed(() => props.snapshot?.results ?? [])

const PAGE_SIZE = 50
const { page, offset } = usePages(() => results.value.length, PAGE_SIZE)
const lastPage = computed(() => Math.max(0, Math.ceil(results.value.length / PAGE_SIZE) - 1))
/** A live run opens on its newest page and stays there as pages are added, unless another page is in view. */
watch([() => props.snapshot?.id, lastPage], ([run, last], [oldRun, oldLast]) => {
  if (run !== oldRun) page.value = progress.value.active ? last : 0
  else if (page.value === oldLast) page.value = last
}, { immediate: true })

const table = ref<{ toTop: () => void }>()
watch(page, () => table.value?.toTop())
const status = computed(() => {
  const snapshot = props.snapshot
  if (!snapshot) {
    if (props.checking) return 'Checking for an active run…'
    return props.waiting ? 'Run started. Waiting for the first result…' : ''
  }
  const limit = progress.value.limitRouter ? `${progress.value.limitRouter} limit` : 'provider limit'
  const names: Record<string, string> = { running: 'Testing routes', completed: 'Completed', cancelled: 'Cancelled', failed: 'Failed', limited: `Stopped on ${limit}` }
  const state = snapshot.state === 'running' && snapshot.resume_at
    ? `Paused on ${limit} until ${new Date(snapshot.resume_at * 1000).toLocaleString()}`
    : names[snapshot.state ?? ''] ?? snapshot.state ?? ''
  return `${state} · ${progress.value.tested} of ${progress.value.planned} routes tested · ${snapshot.attempted} requests used`
    + (snapshot.state === 'limited' ? '. Remaining routes were not tested.' : '')
})

function outcome(result: BenchmarkResult): { text: string; tone: string; dot: string } {
  if (result.rate_limited) return { text: 'Limited', tone: 'muted', dot: '' }
  if (result.requeued) return { text: 'Requeued', tone: 'muted', dot: '' }
  return result.passed ? { text: 'Passed', tone: 'positive', dot: 'ok' } : { text: 'Failed', tone: 'error', dot: 'fail' }
}

const COLUMNS: Column<BenchmarkResult>[] = [
  { id: 'model', label: 'Model', width: 170, text: (result) => result.model_id ?? '' },
  { id: 'result', label: 'Result', width: 110, text: (result) => outcome(result).text },
  { id: 'first', label: 'First token', width: 100, text: (result) => millis(result.first_ms) },
  { id: 'total', label: 'Total', width: 100, text: (result) => millis(result.total_ms) },
  { id: 'note', label: 'Note', width: 200, grow: true, text: (result) => result.error || 'None' },
  { id: 'requests', label: 'Requests', width: 90, text: (result) => result.attempts ?? 0 },
  { id: 'call', label: 'Tool call', width: 90, text: (result) => result.tool_call ? 'Yes' : 'No' },
  { id: 'answer', label: 'Tool result', width: 100, text: (result) => result.tool_result ? 'Yes' : 'No' },
  { id: 'tasks', label: 'Tasks', width: 80, text: (result) => result.tasks == null ? 'None' : `${result.tasks} of 3` },
]

defineExpose({ focus: () => statusLine.value?.focus() })
</script>

<template>
  <section class="bench-panel" :aria-labelledby="id">
    <header class="bench-head">
      <div>
        <h3 :id="id">{{ title }}</h3>
        <p class="small muted">Each route must make a tool call, use the tool result, and solve 2 of 3 small tasks of its tier.</p>
      </div>
      <slot />
    </header>
    <p v-if="snapshot" class="bench-totals number">
      <span><strong>{{ progress.tested }}</strong> tested</span>
      <span class="positive"><strong>{{ progress.passed }}</strong> passed</span>
      <span :class="progress.failed ? 'error' : 'muted'"><strong>{{ progress.failed }}</strong> failed</span>
    </p>
    <div class="row" :hidden="!status">
      <span class="spinner" aria-hidden="true" :hidden="!(progress.active || (!snapshot && (checking || waiting)))" />
      <p ref="statusLine" class="small muted" role="status" tabindex="-1">{{ status }}</p>
    </div>
    <progress v-if="progress.planned" class="bench-progress" aria-label="Benchmark routes tested"
      :max="progress.planned" :value="progress.tested" />
    <p class="small error" role="alert" :hidden="!error">{{ error }}</p>
    <DataTable v-if="results.length" ref="table" class="bench-table small" label="Benchmark results" :columns="COLUMNS" :rows="results.slice(offset, offset + PAGE_SIZE)"
      :row-key="(_result, index) => offset + index" :note="(result) => routerLabel(result.router ?? '')">
      <template #result="{ row }"><span :class="outcome(row).tone"><span class="dot" :class="outcome(row).dot" /> {{ outcome(row).text }}</span></template>
      <template #note="{ row }">{{ row.error }}</template>
    </DataTable>
    <p v-else-if="!status && !error" class="small muted"><slot name="empty" /></p>
    <PageNav v-model:page="page" :total="results.length" :size="PAGE_SIZE" />
  </section>
</template>
