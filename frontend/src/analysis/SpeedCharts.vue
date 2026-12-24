<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData, SpeedSeries } from '../api/api'
import { providerLabel } from '../dashboard/util'
import BarList from './BarList.vue'
import ChartPanel from './ChartPanel.vue'
import DonutPanel from './DonutPanel.vue'
import RankPanel from './RankPanel.vue'
import StatsPanel from './StatsPanel.vue'
import { bucketLabels, duration, providerIcon } from './format'
import type { StatTab } from './format'
import { speedBar } from './lists'
import type { Names } from './lists'
import { firstToken, speedTiles } from './tiles'

const props = defineProps<{ data: AnalysisData; names: Names }>()
const buckets = computed(() => bucketLabels(props.data))

function tab(label: string, { typical, slow, all }: SpeedSeries, before?: ReturnType<typeof firstToken>): StatTab {
  return {
    label, kind: 'lines', format: duration, empty: !all.count,
    series: [
      { name: 'Typical', color: 'var(--chart-1)', values: typical },
      { name: 'Slow (95 of 100 are faster)', color: 'var(--chart-2)', values: slow },
    ],
    tiles: speedTiles(all, before),
  }
}
const tabs = computed(() => {
  const { speed, previous } = props.data
  return [
    tab('First token', speed.first, firstToken(previous)),
    tab('Whole answer', speed.total),
  ]
})
const slices = ({ steps, spread }: SpeedSeries) => spread.map((value, index) => ({
  name: index === 0 ? `Under ${steps[0]} s` : index === steps.length ? `Over ${steps[index - 1]} s` : `${steps[index - 1]} – ${steps[index]} s`,
  color: `var(--ramp-${index + 1})`, value,
}))

const providers = computed(() => [...props.data.speed.providers].sort((a, b) => (a.typical ?? 0) - (b.typical ?? 0))
  .map((item) => speedBar(providerLabel(item.name), providerIcon(item.name), '', item)))
</script>

<template>
  <div class="analysis-top">
    <StatsPanel title="Answer speed" icon="clock" :tabs="tabs" :names="buckets" />
    <div class="analysis-side">
      <DonutPanel title="Time to first token" icon="pulse" :slices="slices(data.speed.first)" unit="answers" />
      <DonutPanel title="Time to whole answer" icon="check" :slices="slices(data.speed.total)" unit="answers" />
    </div>
  </div>
  <ChartPanel title="First token by provider" icon="connections" note="Shorter is better." :empty="!providers.length"><BarList :bars="providers" measure="First token" /></ChartPanel>
  <RankPanel kind="fastest" :data="data" :names="names" />
  <RankPanel v-if="data.speed.slowest.length" class="wide" kind="slowest" :data="data" :names="names" />
</template>
