<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData } from '../api/api'
import BarList from './BarList.vue'
import ChartPanel from './ChartPanel.vue'
import DonutPanel from './DonutPanel.vue'
import StatsPanel from './StatsPanel.vue'
import { bucketLabels, change, modelBar, number, sum } from './format'
import type { StatTab } from './format'

const props = defineProps<{ data: AnalysisData }>()
const tokens = computed(() => props.data.tokens)
const names = computed(() => bucketLabels(props.data))
const series = computed(() => [
  { name: 'Input', color: 'var(--chart-1)', values: tokens.value.input },
  { name: 'Cached input', color: 'var(--chart-2)', values: tokens.value.cached },
  { name: 'Output', color: 'var(--chart-3)', values: tokens.value.output },
])
const tabs = computed<StatTab[]>(() => {
  const { totals, previous } = props.data
  return [{ label: 'Tokens', kind: 'columns', series: series.value, format: number, empty: !tokens.value.reported, tiles: [
    { label: 'Total tokens', value: number(totals.tokens), change: change(totals.tokens, previous?.tokens) },
    { label: 'Average per answer', value: number(totals.answer_tokens && Math.round(totals.answer_tokens)), change: change(totals.answer_tokens, previous?.answer_tokens) },
  ] }]
})
const kinds = computed(() => series.value.map(({ name, color, values }) => ({ name, color, value: sum(values) })))
const counted = computed(() => [
  { name: 'With a token count', color: 'var(--chart-1)', value: tokens.value.reported },
  { name: 'Without, left out', color: 'var(--chart-off)', value: tokens.value.unreported },
])
const models = computed(() => tokens.value.models.map((item) => {
  const { name, where, icon } = modelBar(item)
  const value = item.input + item.cached + item.output
  return { name, icon, value, text: number(value), note: [where, `${number(item.input)} input`, `${number(item.cached)} cached`, `${number(item.output)} output`].filter(Boolean).join(' · ') }
}))
</script>

<template>
  <div class="analysis-top">
    <StatsPanel title="Tokens" icon="models" :tabs="tabs" :names="names" />
    <div class="analysis-side">
      <DonutPanel title="Kinds of tokens" icon="models" :slices="kinds" unit="tokens" />
      <DonutPanel title="Counted answers" icon="check" :slices="counted" unit="answers" />
    </div>
  </div>
  <ChartPanel class="wide" title="Tokens by model" icon="models" :empty="!models.length"><BarList :bars="models" /></ChartPanel>
</template>
