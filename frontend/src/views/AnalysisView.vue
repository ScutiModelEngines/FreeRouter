<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import type { AnalysisRange } from '../api/api'
import AnalysisSkeleton from '../analysis/AnalysisSkeleton.vue'
import BenchmarkCharts from '../analysis/BenchmarkCharts.vue'
import ReliabilityCharts from '../analysis/ReliabilityCharts.vue'
import SpeedCharts from '../analysis/SpeedCharts.vue'
import TokenCharts from '../analysis/TokenCharts.vue'
import TrafficCharts from '../analysis/TrafficCharts.vue'
import { loadNames } from '../analysis/lists'
import { RANGES, range } from '../analysis/range'
import { useApi, usePoll } from '../dashboard/util'
import { narrow } from '../ui/narrow'
import { remembered } from '../ui/remembered'
import SelectMenu from '../ui/SelectMenu.vue'
import StepNav from '../ui/StepNav.vue'
import '../dashboard/pages.css'
import '../analysis/analysis.css'
import { useProblem } from '../notifications/problems'

const VIEWS = [
  { id: 'traffic', label: 'Overview', to: '/analysis', icon: 'pulse' }, { id: 'speed', label: 'Speed', to: '/analysis/speed', icon: 'clock' },
  { id: 'reliability', label: 'Reliability', to: '/analysis/reliability', icon: 'check' }, { id: 'tokens', label: 'Tokens', to: '/analysis/tokens', icon: 'models' },
  { id: 'benchmarks', label: 'Benchmarks', to: '/analysis/benchmarks', icon: 'benchmark' },
]

const route = useRoute()
const view = computed(() => String(route.params.view || 'traffic'))

const api = useApi()
const { data, error, restart } = usePoll(async (signal) => {
  const asked = range.value
  const [analysis, names, runs] = await Promise.all([api.getAnalysis(asked, signal), loadNames(api, signal), api.listFreeModelsBenchmarks(signal)])
  return { range: asked, analysis, names, runs }
}, 60_000)
useProblem(error, restart, () => !!data.value)
const busy = computed(() => !error.value && data.value?.range !== range.value)

const charts = ref<HTMLElement>()
const heights = shallowRef<Record<string, number[]>>()
const last = remembered('analysis', {}, () => heights.value)
const shape = computed(() => `${view.value}${narrow.value ? '.phone' : ''}`)
watch([data, view], () => {
  if (!charts.value) return
  const panels = [...charts.value.querySelectorAll<HTMLElement>('.analysis-top > *'), ...charts.value.querySelectorAll<HTMLElement>(':scope > .chart-panel')]
  heights.value = { ...last, ...heights.value, [shape.value]: panels.map((panel) => panel.offsetHeight) }
}, { flush: 'post' })

function pick(next: string) {
  range.value = next as AnalysisRange
  void restart()
}
</script>

<template>
  <div class="page dash analysis page-fit">
    <h2 class="sr-only">Analysis</h2>
    <div class="analysis-bar">
      <StepNav label="Analysis sections" :steps="VIEWS" :current="view" />
      <SelectMenu :value="range" label="Time" :options="RANGES" @update:value="pick" />
    </div>
    <p v-if="error && !data" class="muted">Not loaded.</p>
    <p v-if="data && !data.analysis.complete" class="muted small" role="status">Older requests are still being counted, so these numbers will grow.</p>
    <div v-if="data" ref="charts" class="analysis-charts" :class="`view-${view}`" :aria-busy="busy">
      <TrafficCharts v-if="view === 'traffic'" :data="data.analysis" :names="data.names" />
      <SpeedCharts v-else-if="view === 'speed'" :data="data.analysis" :names="data.names" />
      <ReliabilityCharts v-else-if="view === 'reliability'" :data="data.analysis" :names="data.names" />
      <TokenCharts v-else-if="view === 'tokens'" :data="data.analysis" :names="data.names" />
      <BenchmarkCharts v-else :runs="data.runs" :start="data.analysis.start" />
    </div>
    <AnalysisSkeleton v-else-if="!error" :view="view" :heights="last[shape]" />
  </div>
</template>
