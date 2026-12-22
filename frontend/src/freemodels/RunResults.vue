<script setup lang="ts">
import { computed, ref } from 'vue'
import type { BenchmarkResult, BenchmarkSnapshot } from '../api/api'
import { benchmarkProgress } from '../lib/freemodels-ui'

const props = defineProps<{ snapshot: BenchmarkSnapshot | null; waiting: boolean; error: string }>()
const statusLine = ref<HTMLParagraphElement>()

const progress = computed(() => benchmarkProgress(props.snapshot ?? {}))
const results = computed(() => props.snapshot?.results ?? [])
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

function outcome(result: BenchmarkResult): string {
  return result.rate_limited ? 'Limited' : result.requeued ? 'Requeued' : result.passed ? 'Passed' : 'Failed'
}

function details(result: BenchmarkResult): string {
  return [
    `${result.router} · ${result.model_id}`,
    `tool call ${result.tool_call ? 'yes' : 'no'}`,
    `tool result ${result.tool_result ? 'yes' : 'no'}`,
    `${result.attempts} request${result.attempts === 1 ? '' : 's'}`,
    result.first_ms != null ? `first ${Math.round(result.first_ms)} ms` : '',
    result.total_ms != null ? `total ${Math.round(result.total_ms)} ms` : '',
    result.rate_limited ? 'rate limited' : '',
    result.requeued ? 'requeued' : '',
    result.error ?? '',
  ].filter(Boolean).join(' · ')
}

defineExpose({ focus: () => statusLine.value?.focus() })
</script>

<template>
  <section class="freemodels-benchmark-card">
    <h3>Benchmark results</h3>
    <p class="freemodels-benchmark-description">Tool call and tool result checks, per route.</p>
    <div class="freemodels-benchmark-metrics">
      <div class="freemodels-benchmark-stat" data-kind="tested"><strong>{{ progress.tested }}</strong><span>Routes tested</span></div>
      <div class="freemodels-benchmark-stat" data-kind="passed"><strong>{{ progress.passed }}</strong><span>Passed</span></div>
      <div class="freemodels-benchmark-stat" data-kind="failed"><strong>{{ progress.failed }}</strong><span>Failed</span></div>
    </div>
    <div class="row freemodels-run-indicator" :hidden="!status">
      <span class="spinner" aria-hidden="true" :hidden="!(progress.active || (waiting && !snapshot))" />
      <p ref="statusLine" class="small muted" role="status" tabindex="-1">{{ status }}</p>
    </div>
    <progress v-if="progress.planned" class="freemodels-run-progress" aria-label="Benchmark routes tested"
      :max="progress.planned" :value="progress.tested" />
    <p class="small error result-note" role="alert" :hidden="!error">{{ error }}</p>
    <p class="freemodels-benchmark-empty results-empty">Run a benchmark to see compatibility and response times.</p>
    <ul class="freemodels-results" :hidden="!results.length">
      <li v-for="(result, index) in results" :key="index" class="freemodels-result" :data-passed="result.passed ? '' : undefined"
        :data-deferred="result.rate_limited || result.requeued ? '' : undefined">
        <span class="freemodels-result-state">{{ outcome(result) }}</span>
        <span class="small muted">{{ details(result) }}</span>
      </li>
    </ul>
  </section>
</template>
