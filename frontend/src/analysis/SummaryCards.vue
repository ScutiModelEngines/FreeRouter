<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData } from '../api/api'
import { duration, number, share, sum } from './format'

const props = defineProps<{ data?: AnalysisData; view: string; period: string }>()

const LEADS: Record<string, string> = { speed: 'first', reliability: 'answered', tokens: 'tokens' }

const cards = computed(() => {
  const totals = props.data?.totals
  return [
    { id: 'requests', label: 'Requests', value: totals && number(totals.requests) },
    { id: 'answered', label: 'Answered', value: totals && share(totals.success_rate) },
    { id: 'first', label: 'Typical first token', value: totals && duration(totals.first_ms) },
    { id: 'tokens', label: 'Tokens', value: totals && (totals.tokens === null ? 'No data' : number(totals.tokens)) },
  ]
})
/** The big card shows what the open section is about. */
const lead = computed(() => cards.value.find((card) => card.id === (LEADS[props.view] ?? 'requests'))!)
const others = computed(() => cards.value.filter((card) => card !== lead.value))

const points = computed<(number | null)[]>(() => {
  if (!props.data) return []
  const { traffic: { answered, failed, stopped }, speed, tokens } = props.data
  switch (lead.value.id) {
    case 'first': return speed.first.typical
    case 'answered': return answered.map((value, index) => value + failed[index] ? value / (value + failed[index]) : null)
    case 'tokens': return answered.map((_, index) => sum([tokens.input[index], tokens.output[index], tokens.cached[index]]))
    default: return answered.map((value, index) => value + failed[index] + stopped[index])
  }
})
/** The line in a 100 x 100 box; places without a value are skipped. */
const line = computed(() => {
  const top = Math.max(0, ...points.value.map((value) => value ?? 0))
  const last = points.value.length - 1
  const known = points.value.flatMap((value, index) => value === null ? [] : [[index / last * 100, 100 - value / top * 94]])
  if (!top || known.length < 2) return null
  const path = `M${known.map((point) => point.map((place) => place.toFixed(2)).join(' ')).join('L')}`
  return { path, area: `${path}V100H${known[0][0].toFixed(2)}z` }
})
</script>

<template>
  <dl class="summary">
    <div class="summary-lead">
      <dt>{{ lead.label }} <span class="muted small">{{ period }}</span></dt>
      <dd><template v-if="lead.value">{{ lead.value }}</template><span v-else class="dash-value" /></dd>
      <dd class="summary-graph" aria-hidden="true">
        <svg v-if="line" viewBox="0 0 100 100" preserveAspectRatio="none"><path class="area" :d="line.area" /><path class="trace" :d="line.path" /></svg>
      </dd>
    </div>
    <div v-for="card in others" :key="card.id" class="summary-side">
      <dt class="small">{{ card.label }}</dt>
      <dd><template v-if="card.value">{{ card.value }}</template><span v-else class="dash-value" /></dd>
    </div>
  </dl>
</template>
