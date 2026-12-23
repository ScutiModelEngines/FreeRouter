<script lang="ts">
import { ref } from 'vue'
import type { AnalysisRange } from '../api/api'

/** Kept while the app is open, so coming back shows the same time. */
const range = ref<AnalysisRange>('7d')
</script>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import BenchmarkCharts from '../analysis/BenchmarkCharts.vue'
import ReliabilityCharts from '../analysis/ReliabilityCharts.vue'
import SpeedCharts from '../analysis/SpeedCharts.vue'
import SummaryCards from '../analysis/SummaryCards.vue'
import TokenCharts from '../analysis/TokenCharts.vue'
import TrafficCharts from '../analysis/TrafficCharts.vue'
import { useApi, usePoll } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import SelectMenu from '../ui/SelectMenu.vue'
import '../dashboard/pages.css'
import '../analysis/analysis.css'

const VIEWS = [
  ['traffic', 'Traffic', '/analysis', 'pulse'], ['speed', 'Speed', '/analysis/speed', 'clock'],
  ['reliability', 'Reliability', '/analysis/reliability', 'check'], ['tokens', 'Tokens', '/analysis/tokens', 'models'],
  ['benchmarks', 'Benchmarks', '/analysis/benchmarks', 'benchmark'],
] as const
const RANGES: { value: AnalysisRange; label: string }[] = [
  { value: '24h', label: 'Last 24 hours' }, { value: '7d', label: 'Last 7 days' }, { value: '30d', label: 'Last 30 days' }, { value: 'all', label: 'All time' },
]

const route = useRoute()
const view = computed(() => String(route.params.view || 'traffic'))
const viewAt = computed(() => Math.max(0, VIEWS.findIndex(([id]) => id === view.value)))
/** The time that the numbers on screen are for. */
const period = computed(() => RANGES.find(({ value }) => value === (data.value?.range ?? range.value))!.label)

const api = useApi()
const { data, error, restart } = usePoll(async (signal) => {
  const asked = range.value
  const [analysis, clients, choices, runs] = await Promise.all([
    api.getAnalysis(asked, signal), api.listClients(signal),
    // Only names: without the catalog the charts show the model IDs.
    api.getFreeModelsChoices(signal).catch(() => ({ models: [] })), api.listFreeModelsBenchmarks(signal),
  ])
  return {
    range: asked, analysis, runs, clientNames: new Map(clients.map((client) => [client.id, client.name])),
    modelNames: new Map(choices.models.flatMap((model) => model.id && model.label ? [[model.id, model.label] as const] : [])),
  }
}, 60_000)
const busy = computed(() => !error.value && data.value?.range !== range.value)

function pick(next: string) {
  range.value = next as AnalysisRange
  void restart()
}
</script>

<template>
  <div class="page dash analysis">
    <h2 class="sr-only">Analysis</h2>
    <div class="analysis-bar">
      <nav class="segmented" aria-label="Analysis sections" :style="{ '--n': VIEWS.length, '--at': `${viewAt * 100}%` }">
        <RouterLink v-for="[id, label, to, icon] in VIEWS" :key="id" :to="to" :title="label" :aria-current="view === id ? 'page' : undefined"><Icon :name="icon" /><span>{{ label }}</span></RouterLink>
      </nav>
      <SelectMenu :value="range" label="Time" :options="RANGES" @update:value="pick" />
    </div>
    <p v-if="error" class="dash-notice" role="alert">
      {{ data ? 'Refresh failed, showing older data.' : '' }} {{ error }}
      <button class="secondary" type="button" @click="restart()">Retry</button>
    </p>
    <p v-if="data && !data.analysis.complete" class="muted small" role="status">Older requests are still being counted, so these numbers will grow.</p>
    <SummaryCards v-if="data || !error" :data="data?.analysis" :view="view" :period="period" :aria-busy="busy" />
    <div v-if="data" class="analysis-charts" :aria-busy="busy">
      <TrafficCharts v-if="view === 'traffic'" :data="data.analysis" :model-names="data.modelNames" :client-names="data.clientNames" />
      <SpeedCharts v-else-if="view === 'speed'" :data="data.analysis" />
      <ReliabilityCharts v-else-if="view === 'reliability'" :data="data.analysis" />
      <TokenCharts v-else-if="view === 'tokens'" :data="data.analysis" />
      <BenchmarkCharts v-else :runs="data.runs" :start="data.analysis.start" />
    </div>
    <div v-else-if="!error" class="analysis-charts" role="status">
      <span class="sr-only">Loading the charts…</span>
      <div class="analysis-skeleton" /><div class="analysis-skeleton" />
    </div>
  </div>
</template>
