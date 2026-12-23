<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData, AnalysisModel, AnalysisSpeed } from '../api/api'
import { providerLabel } from '../dashboard/util'
import BarList from './BarList.vue'
import ChartPanel from './ChartPanel.vue'
import TimeChart from './TimeChart.vue'
import { bucketLabels, duration, modelBar, number, tableOf } from './format'
import type { Bar } from './format'

const props = defineProps<{ data: AnalysisData }>()
const names = computed(() => bucketLabels(props.data))
const charts = computed(() => ([
  ['First token', 'Time until the answer starts, failed routes included.', props.data.speed.first],
  ['Whole answer', 'Time until the answer ends.', props.data.speed.total],
] as const).map(([title, note, { typical, slow }]) => ({
  title, note, empty: typical.every((value) => value === null),
  series: [
    { name: 'Typical', color: 'var(--chart-1)', values: typical },
    { name: 'Slow (95 of 100 are faster)', color: 'var(--chart-2)', values: slow },
  ],
})))

const bar = (name: string, where: string, speed: AnalysisSpeed): Bar => ({
  name, value: speed.typical ?? 0, text: duration(speed.typical),
  note: [where, `slow ${duration(speed.slow)}`, `${number(speed.count)} answers`].filter(Boolean).join(' · '),
})
const routes = (list: (AnalysisModel & AnalysisSpeed)[]) => list.map((item) => {
  const { name, where } = modelBar(item)
  return bar(name, where, item)
})
const providers = computed(() => [...props.data.speed.providers].sort((a, b) => (a.typical ?? 0) - (b.typical ?? 0))
  .map((item) => bar(providerLabel(item.name), '', item)))
</script>

<template>
  <ChartPanel v-for="chart in charts" :key="chart.title" class="wide" :title="chart.title" :note="chart.note" :legend="chart.series" line :empty="chart.empty"
    :table="tableOf('Time', names.labels, chart.series, duration)">
    <TimeChart :label="`${chart.title} over time`" kind="lines" :series="chart.series" v-bind="names" :format="duration" />
  </ChartPanel>
  <ChartPanel title="First token by provider" note="Shorter is better." :empty="!providers.length"><BarList :bars="providers" /></ChartPanel>
  <ChartPanel title="Fastest models" note="First token. Models with 3 answers or more." :empty="!data.speed.fastest.length"><BarList :bars="routes(data.speed.fastest)" /></ChartPanel>
  <ChartPanel v-if="data.speed.slowest.length" title="Slowest models" note="First token. Models with 3 answers or more."><BarList :bars="routes(data.speed.slowest)" /></ChartPanel>
</template>
