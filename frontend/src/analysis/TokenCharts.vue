<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData } from '../api/api'
import DonutPanel from './DonutPanel.vue'
import RankPanel from './RankPanel.vue'
import StatsPanel from './StatsPanel.vue'
import { bucketLabels, number, sum } from './format'
import type { StatTab } from './format'
import type { Names } from './lists'
import { answerTokensTile, tokensTile } from './tiles'

const props = defineProps<{ data: AnalysisData; names: Names }>()
const tokens = computed(() => props.data.tokens)
const buckets = computed(() => bucketLabels(props.data))
const series = computed(() => [
  { name: 'Input', color: 'var(--chart-1)', values: tokens.value.input },
  { name: 'Cached input', color: 'var(--chart-2)', values: tokens.value.cached },
  { name: 'Output', color: 'var(--chart-3)', values: tokens.value.output },
])
const tabs = computed<StatTab[]>(() => [{
  label: 'Tokens', kind: 'columns', series: series.value, format: number, empty: !tokens.value.reported,
  tiles: [tokensTile(props.data), answerTokensTile(props.data)],
}])
const kinds = computed(() => series.value.map(({ name, color, values }) => ({ name, color, value: sum(values) })))
const counted = computed(() => [
  { name: 'With a token count', color: 'var(--chart-1)', value: tokens.value.reported },
  { name: 'Without, left out', color: 'var(--chart-off)', value: tokens.value.unreported },
])
</script>

<template>
  <div class="analysis-top">
    <StatsPanel title="Tokens" icon="models" :tabs="tabs" :names="buckets" />
    <div class="analysis-side">
      <DonutPanel title="Kinds of tokens" icon="models" :slices="kinds" unit="tokens" />
      <DonutPanel title="Counted answers" icon="check" :slices="counted" unit="answers" />
    </div>
  </div>
  <RankPanel class="wide" kind="tokens" :data="data" :names="names" />
</template>
