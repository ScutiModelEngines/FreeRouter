<script setup lang="ts">
import { computed } from 'vue'
import type { BenchmarkSummary } from '../api/api'
import { when } from '../dashboard/util'
import ChartPanel from './ChartPanel.vue'
import TimeChart from './TimeChart.vue'
import { dayOf, number, share, tableOf } from './format'

const props = defineProps<{ runs: BenchmarkSummary[]; start: number }>()
const runs = computed(() => props.runs.filter((run) => run.started_at >= props.start && run.tested).sort((a, b) => a.started_at - b.started_at))
const names = computed(() => ({ ticks: runs.value.map((run) => dayOf(run.started_at)), labels: runs.value.map((run) => when(run.started_at)) }))
const rate = computed(() => [{ name: 'Passed', color: 'var(--chart-1)', values: runs.value.map((run) => run.passed / run.tested) }])
const tested = computed(() => [
  { name: 'Passed', color: 'var(--chart-1)', values: runs.value.map((run) => run.passed) },
  { name: 'Failed', color: 'var(--chart-bad)', values: runs.value.map((run) => run.failed) },
])
</script>

<template>
  <ChartPanel class="wide" title="Pass rate" note="Share of tested routes that passed, one point for each run." :empty="!runs.length" :table="tableOf('Run', names.labels, rate, share)">
    <TimeChart label="Pass rate of each run" kind="lines" :series="rate" v-bind="names" :format="share" :top="1" />
  </ChartPanel>
  <ChartPanel class="wide" title="Routes tested" note="FreeRouter keeps the last 100 runs." :legend="tested" :empty="!runs.length" :table="tableOf('Run', names.labels, tested, number)">
    <TimeChart label="Routes tested in each run" kind="columns" :series="tested" v-bind="names" :format="number" />
  </ChartPanel>
</template>
