<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import type { AnalysisRange } from '../api/api'
import BenchmarkCharts from '../analysis/BenchmarkCharts.vue'
import ReliabilityCharts from '../analysis/ReliabilityCharts.vue'
import SpeedCharts from '../analysis/SpeedCharts.vue'
import TokenCharts from '../analysis/TokenCharts.vue'
import TrafficCharts from '../analysis/TrafficCharts.vue'
import { loadNames } from '../analysis/lists'
import { RANGES, range } from '../analysis/range'
import { useApi, usePoll } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import SelectMenu from '../ui/SelectMenu.vue'
import '../dashboard/pages.css'
import '../analysis/analysis.css'

const VIEWS = [
  ['traffic', 'Overview', '/analysis', 'pulse'], ['speed', 'Speed', '/analysis/speed', 'clock'],
  ['reliability', 'Reliability', '/analysis/reliability', 'check'], ['tokens', 'Tokens', '/analysis/tokens', 'models'],
  ['benchmarks', 'Benchmarks', '/analysis/benchmarks', 'benchmark'],
] as const

const route = useRoute()
const view = computed(() => String(route.params.view || 'traffic'))
const viewAt = computed(() => Math.max(0, VIEWS.findIndex(([id]) => id === view.value)))

const api = useApi()
const { data, error, restart } = usePoll(async (signal) => {
  const asked = range.value
  const [analysis, names, runs] = await Promise.all([api.getAnalysis(asked, signal), loadNames(api, signal), api.listFreeModelsBenchmarks(signal)])
  return { range: asked, analysis, names, runs }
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
    <div v-if="data" class="analysis-charts" :aria-busy="busy">
      <TrafficCharts v-if="view === 'traffic'" :data="data.analysis" :names="data.names" />
      <SpeedCharts v-else-if="view === 'speed'" :data="data.analysis" :names="data.names" />
      <ReliabilityCharts v-else-if="view === 'reliability'" :data="data.analysis" :names="data.names" />
      <TokenCharts v-else-if="view === 'tokens'" :data="data.analysis" :names="data.names" />
      <BenchmarkCharts v-else :runs="data.runs" :start="data.analysis.start" />
    </div>
    <div v-else-if="!error" class="analysis-charts" role="status">
      <span class="sr-only">Loading the charts…</span>
      <div class="analysis-top"><div class="analysis-skeleton" /><div class="analysis-side"><div class="analysis-skeleton" /><div class="analysis-skeleton" /></div></div>
      <div class="analysis-skeleton" /><div class="analysis-skeleton" />
    </div>
  </div>
</template>
