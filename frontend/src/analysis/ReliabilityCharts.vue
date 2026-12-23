<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData } from '../api/api'
import { providerLabel } from '../dashboard/util'
import BarList from './BarList.vue'
import ChartPanel from './ChartPanel.vue'
import HeatGrid from './HeatGrid.vue'
import DonutPanel from './DonutPanel.vue'
import StatsPanel from './StatsPanel.vue'
import { bucketLabels, change, modelBar, number, points, share, sum, thinned } from './format'
import type { StatTab } from './format'

const props = defineProps<{ data: AnalysisData }>()
const reliability = computed(() => props.data.reliability)
const names = computed(() => bucketLabels(props.data))

const providers = computed(() => reliability.value.providers.map(({ name, answered, tried }) => ({
  name: providerLabel(name), end: share(sum(answered) / sum(tried)),
  cells: tried.map((count, index) => count ? answered[index] / count : null),
  tips: tried.map((count, index) => `${names.value.labels[index]}: ${count ? `${number(answered[index])} of ${number(count)} answered` : 'not used'}`),
})))
const providerTable = computed(() => ({
  head: ['Time', ...providers.value.map((row) => row.name)],
  rows: names.value.labels.map((label, index) => [label, ...providers.value.map((row) => {
    const cell = row.cells[index]
    return cell === null ? 'Not used' : share(cell)
  })]),
}))
const columns = computed(() => thinned(names.value.ticks, names.value.ticks.length / 8))

const reasons = computed(() => [
  { name: 'Rate limited', color: 'var(--chart-1)', values: reliability.value.reasons.rate_limited },
  { name: 'Timeout', color: 'var(--chart-2)', values: reliability.value.reasons.timeout },
  { name: 'Rejected', color: 'var(--chart-3)', values: reliability.value.reasons.rejected },
  { name: 'Other error', color: 'var(--chart-4)', values: reliability.value.reasons.error },
])
const failures = computed(() => reasons.value.map(({ name, color, values }) => ({ name, color, value: sum(values) })))
const tabs = computed<StatTab[]>(() => {
  const { totals, previous, traffic: { answered, failed } } = props.data
  const tries = sum(failures.value.map((item) => item.value))
  const all = sum(reliability.value.providers.flatMap((item) => item.tried))
  return [
    { label: 'Success rate', kind: 'lines', format: share, top: 1, empty: totals.success_rate === null,
      series: [{ name: 'Success rate', color: 'var(--chart-1)', values: answered.map((value, index) => value + failed[index] ? value / (value + failed[index]) : null) }],
      tiles: [
        { label: 'Success rate', value: share(totals.success_rate), change: points(totals.success_rate, previous?.success_rate) },
        { label: 'Failed requests', value: number(totals.failed), change: change(totals.failed, previous?.failed) },
      ] },
    { label: 'Failed tries', kind: 'columns', format: number, empty: !tries, series: reasons.value, tiles: [
      { label: 'Failed tries', value: number(tries) },
      { label: 'Of all tries', value: all ? share(tries / all) : 'No data' },
    ] },
  ]
})

const failover = computed(() => {
  const { first, other, none } = reliability.value.failover
  return [
    { name: 'First route', color: 'var(--chart-1)', value: first }, { name: 'Another route', color: 'var(--chart-4)', value: other },
    { name: 'No route', color: 'var(--chart-bad)', value: none },
  ]
})
const models = computed(() => reliability.value.models.map((item) => {
  const { name, where, icon } = modelBar(item)
  return { name, icon, value: item.failed, text: number(item.failed), note: `${where} · of ${number(item.tried)} tries` }
}))
</script>

<template>
  <div class="analysis-top">
    <StatsPanel title="Reliability" icon="check" :tabs="tabs" :names="names" />
    <div class="analysis-side">
      <DonutPanel title="Failover: who answered" icon="routes" :slices="failover" unit="requests" />
      <DonutPanel title="Why routes failed" icon="info" :slices="failures" unit="tries" />
    </div>
  </div>
  <ChartPanel class="wide" title="Success by provider" icon="connections" note="Tries that gave an answer. An outlined box means the provider was not used." :empty="!providers.length" :table="providerTable">
    <HeatGrid :rows="providers" :columns="columns" low="0%" high="100%" />
  </ChartPanel>
  <ChartPanel class="wide" title="Models that fail most" icon="models" note="Failed tries." :empty="!models.length"><BarList :bars="models" /></ChartPanel>
</template>
