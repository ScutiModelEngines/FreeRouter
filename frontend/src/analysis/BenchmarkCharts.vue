<script setup lang="ts">
import { computed } from 'vue'
import type { BenchmarkSummary } from '../api/api'
import { when } from '../dashboard/util'
import DonutPanel from './DonutPanel.vue'
import StatsPanel from './StatsPanel.vue'
import { dayOf, number, share, sum } from './format'
import type { StatTab } from './format'

const props = defineProps<{ runs: BenchmarkSummary[]; start: number }>()
const runs = computed(() => props.runs.filter((run) => run.started_at >= props.start && run.tested).sort((a, b) => a.started_at - b.started_at))
const names = computed(() => ({ ticks: runs.value.map((run) => dayOf(run.started_at)), labels: runs.value.map((run) => when(run.started_at)) }))
const passed = computed(() => runs.value.map((run) => run.passed))
const failed = computed(() => runs.value.map((run) => run.failed))
const tested = computed(() => runs.value.map((run) => run.tested))

const tabs = computed<StatTab[]>(() => {
  const empty = !runs.value.length
  const tiles = [
    { label: 'Runs', value: number(runs.value.length) },
    { label: 'Routes that passed', value: empty ? 'No data' : share(sum(passed.value) / sum(tested.value)) },
  ]
  return [
    { label: 'Pass rate', kind: 'lines', format: share, top: 1, empty, tiles, series: [{ name: 'Passed', color: 'var(--chart-1)', values: runs.value.map((run) => run.passed / run.tested) }] },
    { label: 'Routes tested', kind: 'columns', format: number, empty, tiles, series: [
      { name: 'Passed', color: 'var(--chart-1)', values: passed.value }, { name: 'Failed', color: 'var(--chart-bad)', values: failed.value },
    ] },
  ]
})
const slices = (good: number, bad: number) => [
  { name: 'Passed', color: 'var(--chart-1)', value: good }, { name: 'Failed', color: 'var(--chart-bad)', value: bad },
]
</script>

<template>
  <div class="analysis-top">
    <StatsPanel title="Benchmark runs" icon="benchmark" note="One point for each run. FreeRouter keeps the last 100 runs." :tabs="tabs" :names="names" first="Run" />
    <div class="analysis-side">
      <DonutPanel title="Latest run" icon="clock" :slices="slices(passed[passed.length - 1] ?? 0, failed[failed.length - 1] ?? 0)" unit="routes" />
      <DonutPanel title="All runs" icon="benchmark" :slices="slices(sum(passed), sum(failed))" unit="tests" />
    </div>
  </div>
</template>
