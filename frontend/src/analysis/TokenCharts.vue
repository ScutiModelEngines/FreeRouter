<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData } from '../api/api'
import BarList from './BarList.vue'
import ChartPanel from './ChartPanel.vue'
import TimeChart from './TimeChart.vue'
import { bucketLabels, modelBar, number, tableOf } from './format'

const props = defineProps<{ data: AnalysisData }>()
const tokens = computed(() => props.data.tokens)
const names = computed(() => bucketLabels(props.data))
const series = computed(() => [
  { name: 'Input', color: 'var(--chart-1)', values: tokens.value.input },
  { name: 'Cached input', color: 'var(--chart-2)', values: tokens.value.cached },
  { name: 'Output', color: 'var(--chart-3)', values: tokens.value.output },
])
const note = computed(() => tokens.value.unreported
  ? `${number(tokens.value.unreported)} of ${number(tokens.value.unreported + tokens.value.reported)} answers came without a token count and are not included.` : undefined)
const models = computed(() => tokens.value.models.map((item) => {
  const { name, where } = modelBar(item)
  const value = item.input + item.cached + item.output
  return { name, value, text: number(value), note: [where, `${number(item.input)} input`, `${number(item.cached)} cached`, `${number(item.output)} output`].filter(Boolean).join(' · ') }
}))
</script>

<template>
  <ChartPanel class="wide" title="Tokens" :note="note" :legend="series" :empty="!tokens.reported" :table="tableOf('Time', names.labels, series, number)">
    <TimeChart label="Tokens over time" kind="columns" :series="series" v-bind="names" :format="number" />
  </ChartPanel>
  <ChartPanel class="wide" title="Tokens by model" :empty="!models.length"><BarList :bars="models" /></ChartPanel>
</template>
