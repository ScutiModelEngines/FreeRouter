<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData } from '../api/api'
import { providerLabel } from '../dashboard/util'
import BarList from './BarList.vue'
import ChartPanel from './ChartPanel.vue'
import HeatGrid from './HeatGrid.vue'
import TimeChart from './TimeChart.vue'
import { bucketLabels, modelBar, number, share, sum, tableOf, thinned } from './format'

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
const noFailure = computed(() => !reasons.value.some((item) => sum(item.values)))

const failover = computed(() => {
  const { first, other, none } = reliability.value.failover
  const total = first + other + none
  return total ? ([['First route answered', first], ['Another route answered', other], ['No route answered', none]] as const)
    .map(([name, value]) => ({ name, value, text: share(value / total), note: `${number(value)} requests` })) : []
})
const models = computed(() => reliability.value.models.map((item) => {
  const { name, where } = modelBar(item)
  return { name, value: item.failed, text: number(item.failed), note: `${where} · of ${number(item.tried)} tries` }
}))
</script>

<template>
  <ChartPanel class="wide" title="Success by provider" note="Tries that gave an answer. An outlined box means the provider was not used." :empty="!providers.length" :table="providerTable">
    <HeatGrid :rows="providers" :columns="columns" low="0%" high="100%" />
  </ChartPanel>
  <ChartPanel class="wide" title="Why routes failed" note="FreeRouter tries another route after most of these." :legend="reasons" :empty="noFailure" :table="tableOf('Time', names.labels, reasons, number)">
    <TimeChart label="Failed tries over time" kind="columns" :series="reasons" v-bind="names" :format="number" />
  </ChartPanel>
  <ChartPanel title="Failover" note="Which route gave the answer." :empty="!failover.length"><BarList :bars="failover" /></ChartPanel>
  <ChartPanel title="Models that fail most" note="Failed tries." :empty="!models.length"><BarList :bars="models" /></ChartPanel>
</template>
