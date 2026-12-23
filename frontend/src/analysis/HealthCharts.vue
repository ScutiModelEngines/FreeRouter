<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData } from '../api/api'
import { PROVIDER_IDS, providerLabel } from '../dashboard/util'
import ChartPanel from './ChartPanel.vue'
import HeatGrid from './HeatGrid.vue'
import TimeChart from './TimeChart.vue'
import { bucketLabels, dayOf, number, sum, tableOf, thinned } from './format'

const props = defineProps<{ data: AnalysisData }>()
const buckets = computed(() => bucketLabels(props.data))
const columns = computed(() => thinned(buckets.value.ticks, buckets.value.ticks.length / 8))
const since = computed(() => props.data.health.since === null ? 'The first check comes a minute after FreeRouter starts.' : `Recorded since ${dayOf(props.data.health.since)}.`)
/** In the usual order, so a provider keeps its color. */
const providers = computed(() => PROVIDER_IDS.flatMap((id, index) => {
  const item = props.data.health.providers.find(({ name }) => name === id)
  return item ? [{ ...item, name: providerLabel(id), color: `var(--chart-${index + 1})` }] : []
}))

/** A share of 100% means no check failed. */
const uptime = (healthy: number, checked: number) => healthy === checked ? '100%' : `${Math.floor(healthy / checked * 100)}%`
const health = computed(() => providers.value.map(({ name, healthy, checked }) => ({
  name, end: uptime(sum(healthy), sum(checked)),
  cells: checked.map((count, index) => count ? healthy[index] / count : null),
  tips: checked.map((count, index) => `${buckets.value.labels[index]}: ${count ? `healthy in ${number(healthy[index])} of ${number(count)} checks` : 'not checked'}`),
})))
const healthTable = computed(() => ({
  head: ['Time', ...providers.value.map(({ name }) => name)],
  rows: buckets.value.labels.map((label, index) => [label, ...providers.value.map(({ healthy, checked }) =>
    checked[index] ? uptime(healthy[index], checked[index]) : 'Not checked')]),
}))

const average = (value: number) => value > 0 && value < .1 ? '< 0.1' : number(+value.toFixed(1))
const resting = computed(() => providers.value.map(({ name, color, cooled }) => ({ name, color, values: cooled })))
const known = computed(() => resting.value.some(({ values }) => values.some((value) => value !== null)))
</script>

<template>
  <ChartPanel class="wide" title="Provider health" icon="pulse" :note="`Checked every 5 minutes. An outlined box means no check was made. ${since}`" :empty="!providers.length" :table="healthTable">
    <HeatGrid :rows="health" :columns="columns" low="0%" high="100%" />
  </ChartPanel>
  <ChartPanel class="wide timed" title="Routes in cooldown" icon="clock" :note="`Average number of routes resting at the same time. ${since}`" :legend="resting" :empty="!known"
    :table="tableOf('Time', buckets.labels, resting, average)">
    <TimeChart label="Routes in cooldown over time" kind="columns" :series="resting" v-bind="buckets" :format="average" />
  </ChartPanel>
</template>
