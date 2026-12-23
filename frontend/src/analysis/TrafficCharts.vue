<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData, ResultCounts } from '../api/api'
import { PROVIDER_IDS, providerLabel } from '../dashboard/util'
import BarList from './BarList.vue'
import ChartPanel from './ChartPanel.vue'
import DonutPanel from './DonutPanel.vue'
import HeatGrid from './HeatGrid.vue'
import StatsPanel from './StatsPanel.vue'
import { bucketLabels, change, duration, number, points, share, sum } from './format'
import type { Bar, StatTab } from './format'

const props = defineProps<{ data: AnalysisData; modelNames: Map<string, string>; clientNames: Map<string, string> }>()

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const TIERS = ['light', 'standard', 'heavy', 'extreme']
const clock = (hour: number) => `${String(hour % 24).padStart(2, '0')}:00`
const traffic = computed(() => props.data.traffic)
const names = computed(() => bucketLabels(props.data))
const one = (name: string, values: (number | null)[]) => [{ name, color: 'var(--chart-1)', values }]

const tabs = computed<StatTab[]>(() => {
  const { totals, previous, tokens, speed } = props.data
  const { answered, failed, stopped } = traffic.value
  const requests = answered.map((value, index) => value + failed[index] + stopped[index])
  return [
    { label: 'Requests', kind: 'columns', series: one('Requests', requests), format: number, empty: !totals.requests, tiles: [
      { label: 'Total requests', value: number(totals.requests), change: change(totals.requests, previous?.requests) },
      { label: 'Success rate', value: share(totals.success_rate), change: points(totals.success_rate, previous?.success_rate) },
    ] },
    { label: 'Failed', kind: 'columns', series: one('Failed', failed), format: number, empty: !totals.failed, tiles: [
      { label: 'Failed requests', value: number(totals.failed), change: change(totals.failed, previous?.failed) },
      { label: 'Stopped by the client', value: number(sum(stopped)) },
    ] },
    { label: 'Tokens', kind: 'columns', series: one('Tokens', answered.map((_, index) => tokens.input[index] + tokens.cached[index] + tokens.output[index])), format: number, empty: !tokens.reported, tiles: [
      { label: 'Total tokens', value: number(totals.tokens), change: change(totals.tokens, previous?.tokens) },
      { label: 'Average per answer', value: number(totals.answer_tokens && Math.round(totals.answer_tokens)), change: change(totals.answer_tokens, previous?.answer_tokens) },
    ] },
    { label: 'First token', kind: 'columns', series: one('Typical first token', speed.first.typical), format: duration, empty: totals.first_ms === null, tiles: [
      { label: 'Typical first token', value: duration(totals.first_ms), change: change(totals.first_ms, previous?.first_ms) },
      { label: 'Slow first token', value: duration(totals.first_slow_ms), change: change(totals.first_slow_ms, previous?.first_slow_ms) },
    ] },
  ]
})

const results = computed(() => [
  { name: 'Answered', color: 'var(--chart-1)', value: sum(traffic.value.answered) },
  { name: 'Failed', color: 'var(--chart-bad)', value: sum(traffic.value.failed) },
  { name: 'Stopped by client', color: 'var(--chart-off)', value: sum(traffic.value.stopped) },
])
// Each provider keeps its color, whatever its share.
const providers = computed(() => PROVIDER_IDS.map((id, index) => ({
  name: providerLabel(id), color: `var(--chart-${index + 1})`, value: traffic.value.providers.find((item) => item.name === id)?.answered ?? 0,
})).filter((slice) => slice.value))

const busiest = computed(() => Math.max(1, ...traffic.value.hours.flat()))
const hours = computed(() => traffic.value.hours.map((cells, day) => ({
  name: DAYS[day], cells: cells.map((value) => value / busiest.value),
  tips: cells.map((value, hour) => `${DAYS[day]} ${clock(hour)} – ${clock(hour + 1)}: ${number(value)} requests`),
})))
const hourTable = computed(() => ({ head: ['Hour', ...DAYS], rows: Array.from({ length: 24 }, (_, hour) => [clock(hour), ...traffic.value.hours.map((cells) => cells[hour])]) }))

function bars(list: ({ name: string | null } & ResultCounts)[], label: (name: string) => string, icon: (name: string) => string): Bar[] {
  return list.map((item) => {
    const value = item.answered + item.failed + item.stopped
    const note = [item.failed && `${number(item.failed)} failed`, item.stopped && `${number(item.stopped)} stopped`].filter(Boolean).join(', ')
    return { name: item.name === null ? 'All others' : label(item.name), icon: icon(item.name ?? ''), value, text: number(value), note: note || 'All answered' }
  })
}
const models = computed(() => bars(traffic.value.models, (name) => props.modelNames.get(name) ?? (name || 'No model named'), (name) => {
  const tier = TIERS.find((item) => name === `freemodels-${item}`)
  return tier ? `t-${tier}` : 'models'
}))
const clients = computed(() => bars(traffic.value.clients, (name) => props.clientNames.get(name) ?? `Deleted key (${name})`, () => 'keys'))
</script>

<template>
  <div class="analysis-top">
    <StatsPanel title="General stats" icon="benchmark" :tabs="tabs" :names="names" />
    <div class="analysis-side">
      <DonutPanel title="Results" icon="check" :slices="results" unit="requests" />
      <DonutPanel title="Providers" icon="connections" :slices="providers" unit="answers" />
    </div>
  </div>
  <ChartPanel title="Requested models" icon="models" :empty="!models.length"><BarList :bars="models" /></ChartPanel>
  <ChartPanel title="Client keys" icon="keys" :empty="!clients.length"><BarList :bars="clients" /></ChartPanel>
  <ChartPanel class="wide" title="Busiest hours" icon="clock" note="Requests by weekday and hour, in your time zone." :empty="!data.totals.requests" :table="hourTable">
    <HeatGrid :rows="hours" :columns="[0, 3, 6, 9, 12, 15, 18, 21].map((at) => ({ at, text: clock(at) }))" low="0" :high="number(busiest)" />
  </ChartPanel>
</template>
