<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData, AnalysisModel, AnalysisSpeed, SpeedSeries } from '../api/api'
import { providerLabel } from '../dashboard/util'
import BarList from './BarList.vue'
import ChartPanel from './ChartPanel.vue'
import DonutPanel from './DonutPanel.vue'
import StatsPanel from './StatsPanel.vue'
import { bucketLabels, change, duration, modelBar, number, providerIcon } from './format'
import type { Bar, StatTab } from './format'

const props = defineProps<{ data: AnalysisData }>()
const names = computed(() => bucketLabels(props.data))

function tab(label: string, { typical, slow, all }: SpeedSeries, before?: { typical: number | null; slow: number | null }): StatTab {
  return {
    label, kind: 'lines', format: duration, empty: !all.count,
    series: [
      { name: 'Typical', color: 'var(--chart-1)', values: typical },
      { name: 'Slow (95 of 100 are faster)', color: 'var(--chart-2)', values: slow },
    ],
    tiles: [
      { label: 'Typical', value: duration(all.typical), change: change(all.typical, before?.typical) },
      { label: 'Slow', value: duration(all.slow), change: change(all.slow, before?.slow) },
    ],
  }
}
const tabs = computed(() => {
  const { speed, previous } = props.data
  return [
    tab('First token', speed.first, previous ? { typical: previous.first_ms, slow: previous.first_slow_ms } : undefined),
    tab('Whole answer', speed.total),
  ]
})
const slices = ({ steps, spread }: SpeedSeries) => spread.map((value, index) => ({
  name: index === 0 ? `Under ${steps[0]} s` : index === steps.length ? `Over ${steps[index - 1]} s` : `${steps[index - 1]} – ${steps[index]} s`,
  color: `var(--ramp-${index + 1})`, value,
}))

const bar = (name: string, icon: string, where: string, speed: AnalysisSpeed): Bar => ({
  name, icon, value: speed.typical ?? 0, text: duration(speed.typical),
  note: [where, `slow ${duration(speed.slow)}`, `${number(speed.count)} answers`].filter(Boolean).join(' · '),
})
const routes = (list: (AnalysisModel & AnalysisSpeed)[]) => list.map((item) => {
  const { name, where, icon } = modelBar(item)
  return bar(name, icon, where, item)
})
const providers = computed(() => [...props.data.speed.providers].sort((a, b) => (a.typical ?? 0) - (b.typical ?? 0))
  .map((item) => bar(providerLabel(item.name), providerIcon(item.name), '', item)))
</script>

<template>
  <div class="analysis-top">
    <StatsPanel title="Answer speed" icon="clock" :tabs="tabs" :names="names" />
    <div class="analysis-side">
      <DonutPanel title="Time to first token" icon="pulse" :slices="slices(data.speed.first)" unit="answers" />
      <DonutPanel title="Time to whole answer" icon="check" :slices="slices(data.speed.total)" unit="answers" />
    </div>
  </div>
  <ChartPanel title="First token by provider" icon="connections" note="Shorter is better." :empty="!providers.length"><BarList :bars="providers" /></ChartPanel>
  <ChartPanel title="Fastest models" icon="models" note="First token. Models with 3 answers or more." :empty="!data.speed.fastest.length"><BarList :bars="routes(data.speed.fastest)" /></ChartPanel>
  <ChartPanel v-if="data.speed.slowest.length" class="wide" title="Slowest models" icon="models" note="First token. Models with 3 answers or more."><BarList :bars="routes(data.speed.slowest)" /></ChartPanel>
</template>
