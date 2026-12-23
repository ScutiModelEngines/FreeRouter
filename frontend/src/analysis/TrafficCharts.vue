<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData } from '../api/api'
import { PROVIDER_IDS, providerLabel } from '../dashboard/util'
import ChartPanel from './ChartPanel.vue'
import DonutPanel from './DonutPanel.vue'
import HeatGrid from './HeatGrid.vue'
import RankPanel from './RankPanel.vue'
import StatsPanel from './StatsPanel.vue'
import { bucketLabels, duration, number, sum } from './format'
import type { StatTab } from './format'
import type { Names } from './lists'
import { answerTokensTile, failedTile, firstToken, requestsTile, speedTiles, stoppedTile, successTile, tokensTile } from './tiles'

const props = defineProps<{ data: AnalysisData; names: Names }>()

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const clock = (hour: number) => `${String(hour % 24).padStart(2, '0')}:00`
const traffic = computed(() => props.data.traffic)
const buckets = computed(() => bucketLabels(props.data))
const one = (name: string, values: (number | null)[]) => [{ name, color: 'var(--chart-1)', values }]

const tabs = computed<StatTab[]>(() => {
  const { totals, previous, tokens, speed } = props.data
  const { answered, failed, stopped } = traffic.value
  const requests = answered.map((value, index) => value + failed[index] + stopped[index])
  return [
    { label: 'Requests', kind: 'columns', series: one('Requests', requests), format: number, empty: !totals.requests, tiles: [requestsTile(props.data), successTile(props.data)] },
    { label: 'Failed', kind: 'columns', series: one('Failed', failed), format: number, empty: !totals.failed, tiles: [failedTile(props.data), stoppedTile(props.data)] },
    { label: 'Tokens', kind: 'columns', series: one('Tokens', answered.map((_, index) => tokens.input[index] + tokens.cached[index] + tokens.output[index])), format: number, empty: !tokens.reported, tiles: [tokensTile(props.data), answerTokensTile(props.data)] },
    { label: 'First token', kind: 'columns', series: one('Typical first token', speed.first.typical), format: duration, empty: totals.first_ms === null, tiles: speedTiles(speed.first.all, firstToken(previous), ' first token') },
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
</script>

<template>
  <div class="analysis-top">
    <StatsPanel title="General stats" icon="benchmark" :tabs="tabs" :names="buckets" />
    <div class="analysis-side">
      <DonutPanel title="Results" icon="check" :slices="results" unit="requests" />
      <DonutPanel title="Providers" icon="connections" :slices="providers" unit="answers" />
    </div>
  </div>
  <RankPanel kind="models" :data="data" :names="names" />
  <RankPanel kind="clients" :data="data" :names="names" />
  <ChartPanel class="wide" title="Busiest hours" icon="clock" note="Requests by weekday and hour, in your time zone." :empty="!data.totals.requests" :table="hourTable">
    <HeatGrid :rows="hours" :columns="[0, 3, 6, 9, 12, 15, 18, 21].map((at) => ({ at, text: clock(at) }))" low="0" :high="number(busiest)" />
  </ChartPanel>
</template>
