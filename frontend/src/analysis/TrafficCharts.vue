<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData, ResultCounts } from '../api/api'
import { providerLabel } from '../dashboard/util'
import BarList from './BarList.vue'
import ChartPanel from './ChartPanel.vue'
import HeatGrid from './HeatGrid.vue'
import TimeChart from './TimeChart.vue'
import { bucketLabels, number, sum, tableOf } from './format'
import type { Bar } from './format'

const props = defineProps<{ data: AnalysisData; modelNames: Map<string, string>; clientNames: Map<string, string> }>()

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const clock = (hour: number) => `${String(hour % 24).padStart(2, '0')}:00`
const traffic = computed(() => props.data.traffic)
const names = computed(() => bucketLabels(props.data))
const series = computed(() => [
  { name: 'Answered', color: 'var(--chart-1)', values: traffic.value.answered },
  { name: 'Failed', color: 'var(--chart-bad)', values: traffic.value.failed },
  { name: 'Stopped by the client', color: 'var(--chart-off)', values: traffic.value.stopped },
])
const busiest = computed(() => Math.max(1, ...traffic.value.hours.flat()))
const hours = computed(() => traffic.value.hours.map((cells, day) => ({
  name: DAYS[day], cells: cells.map((value) => value / busiest.value),
  tips: cells.map((value, hour) => `${DAYS[day]} ${clock(hour)} – ${clock(hour + 1)}: ${number(value)} requests`),
})))
const hourTable = computed(() => ({ head: ['Hour', ...DAYS], rows: Array.from({ length: 24 }, (_, hour) => [clock(hour), ...traffic.value.hours.map((cells) => cells[hour])]) }))

function bars(list: ({ name: string | null } & ResultCounts)[], label: (name: string) => string): Bar[] {
  return list.map((item) => {
    const value = item.answered + item.failed + item.stopped
    const note = [item.failed && `${number(item.failed)} failed`, item.stopped && `${number(item.stopped)} stopped`].filter(Boolean).join(', ')
    return { name: item.name === null ? 'All others' : label(item.name), value, text: number(value), note: note || 'All answered' }
  })
}
const models = computed(() => bars(traffic.value.models, (name) => props.modelNames.get(name) ?? (name || 'No model named')))
const clients = computed(() => bars(traffic.value.clients, (name) => props.clientNames.get(name) ?? `Deleted key (${name})`))
const providers = computed(() => traffic.value.providers.filter((item) => item.answered).sort((a, b) => b.answered - a.answered)
  .map((item) => ({ name: providerLabel(item.name), value: item.answered, text: number(item.answered) })))
const none = computed(() => !props.data.totals.requests)
</script>

<template>
  <ChartPanel class="wide" title="Requests by result" :legend="series" :empty="none" :table="tableOf('Time', names.labels, series, number)">
    <TimeChart label="Requests over time" kind="columns" :series="series" v-bind="names" :format="number" />
  </ChartPanel>
  <ChartPanel class="wide" title="Busiest hours" note="Requests by weekday and hour, in your time zone." :empty="none" :table="hourTable">
    <HeatGrid :rows="hours" :columns="[0, 3, 6, 9, 12, 15, 18, 21].map((at) => ({ at, text: clock(at) }))" low="0" :high="number(busiest)" />
  </ChartPanel>
  <ChartPanel title="Requested models" :empty="!models.length"><BarList :bars="models" /></ChartPanel>
  <ChartPanel title="Providers" note="Answers sent by each provider." :empty="!providers.length"><BarList :bars="providers" /></ChartPanel>
  <ChartPanel title="Client keys" :empty="!clients.length || !sum(clients.map((bar) => bar.value))"><BarList :bars="clients" /></ChartPanel>
</template>
