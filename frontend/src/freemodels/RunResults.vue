<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import type { BenchmarkResult, BenchmarkSnapshot } from '../api/api'
import { millis } from '../dashboard/util'
import { benchmarkProgress } from '../lib/freemodels-ui'
import PageNav from '../ui/PageNav.vue'
import { usePages } from '../ui/usePages'
import { routerLabel } from './constants'

const props = defineProps<{ title: string; snapshot: BenchmarkSnapshot | null; waiting: boolean; error: string }>()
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

const table = ref<HTMLElement>()
watch(page, () => { if (table.value) table.value.scrollTop = 0 })
const status = computed(() => {
  const snapshot = props.snapshot
  if (!snapshot) return props.waiting ? 'Run started. Waiting for the first result…' : ''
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

defineExpose({ focus: () => statusLine.value?.focus() })
</script>

<template>
  <section class="bench-panel" :aria-labelledby="id">
    <header class="bench-head">
      <div>
        <h3 :id="id">{{ title }}</h3>
        <p class="small muted">Each route must make a tool call and use the tool result.</p>
      </div>
      <slot />
    </header>
    <p v-if="snapshot" class="bench-totals number">
      <span><strong>{{ progress.tested }}</strong> tested</span>
      <span class="positive"><strong>{{ progress.passed }}</strong> passed</span>
      <span :class="progress.failed ? 'error' : 'muted'"><strong>{{ progress.failed }}</strong> failed</span>
    </p>
    <div class="row" :hidden="!status">
      <span class="spinner" aria-hidden="true" :hidden="!(progress.active || (waiting && !snapshot))" />
      <p ref="statusLine" class="small muted" role="status" tabindex="-1">{{ status }}</p>
    </div>
    <progress v-if="progress.planned" class="bench-progress" aria-label="Benchmark routes tested"
      :max="progress.planned" :value="progress.tested" />
    <p class="small error" role="alert" :hidden="!error">{{ error }}</p>
    <div v-if="results.length" ref="table" class="table-wrap bench-table small" role="region" aria-label="Benchmark results" tabindex="0">
      <table>
        <thead><tr><th scope="col">Result</th><th scope="col">Provider</th><th scope="col">Model</th><th scope="col">Tool call</th><th scope="col">Tool result</th><th scope="col">Requests</th><th scope="col">First token</th><th scope="col">Total</th><th scope="col">Note</th></tr></thead>
        <tbody>
          <tr v-for="(result, index) in results.slice(offset, offset + PAGE_SIZE)" :key="offset + index">
            <td :class="outcome(result).tone"><span class="dot" :class="outcome(result).dot" /> {{ outcome(result).text }}</td>
            <td>{{ routerLabel(result.router ?? '') }}</td>
            <td>{{ result.model_id }}</td>
            <td>{{ result.tool_call ? 'Yes' : 'No' }}</td>
            <td>{{ result.tool_result ? 'Yes' : 'No' }}</td>
            <td>{{ result.attempts }}</td>
            <td>{{ millis(result.first_ms) }}</td>
            <td>{{ millis(result.total_ms) }}</td>
            <td class="bench-note">{{ result.error }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-else-if="!status && !error" class="small muted"><slot name="empty" /></p>
    <PageNav v-model:page="page" :total="results.length" :size="PAGE_SIZE" />
  </section>
</template>
