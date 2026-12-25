<script setup lang="ts">
import { computed, inject, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { transportKey } from '../api/api'
import BenchmarkHistory from '../freemodels/BenchmarkHistory.vue'
import BenchmarkRun from '../freemodels/BenchmarkRun.vue'
import { useStatus } from '../freemodels/useStatus'
import { useProblem } from '../notifications/problems'
import Icon from '../ui/Icon.vue'

const STEPS = [['setup', 'Setup', '/benchmark', 'gear'], ['plan', 'Plan', '/benchmark/plan', 'plan'], ['results', 'Results', '/benchmark/results', 'pulse']] as const

const api = inject(transportKey)!
const route = useRoute()
const { data, error, loading, load, reload, retry } = useStatus(api)
useProblem(error, retry, () => !!data.value)
void load(true) // disabled routes too

const view = computed(() => String(route.params.view || 'setup'))
const run = ref<InstanceType<typeof BenchmarkRun>>()
const history = computed(() => view.value === 'history')
/** Results tables take the remaining height, like the route list on Setup. */
const fill = computed(() => view.value === 'setup' || view.value === 'results' || (history.value && Boolean(route.query.run)))

/** Where each section was left, so switching sections returns there. */
const last = reactive({ benchmark: '/benchmark', history: '/benchmark/history' })
watch(() => route.fullPath, (path) => {
  if (route.path.startsWith('/benchmark')) last[history.value ? 'history' : 'benchmark'] = path
}, { immediate: true })

/** Hover background of the steps: appears in place, slides between steps, fades out where it was. */
const hover = reactive({ on: false, slide: false, x: 0, width: 0 })
function hoverStep(event: PointerEvent) {
  if (event.pointerType === 'touch') return
  const link = event.currentTarget as HTMLElement
  Object.assign(hover, { on: true, slide: hover.on, x: link.offsetLeft, width: link.offsetWidth })
}
</script>

<template>
  <div class="page freemodels-card" :class="{ 'bench-fill': fill }">
    <h2 class="sr-only">Benchmark</h2>
    <div class="bench-nav">
      <nav class="segmented" aria-label="Benchmark sections">
        <RouterLink :to="last.benchmark" title="Benchmark" :aria-current="history ? undefined : 'page'"><Icon name="benchmark" /><span>Benchmark</span></RouterLink>
        <RouterLink :to="history ? '/benchmark/history' : last.history" title="History" :aria-current="history ? 'page' : undefined"><Icon name="clock" /><span>History</span></RouterLink>
      </nav>
      <nav v-if="!history" class="bench-steps" :class="{ hovering: hover.on, sliding: hover.slide }" aria-label="Benchmark steps"
        :style="{ '--hover-x': `${hover.x}px`, '--hover-width': `${hover.width}px` }" @pointerleave="hover.on = false">
        <RouterLink v-for="[id, label, to, icon] in STEPS" :key="id" :to="to" :title="label" :aria-current="view === id ? 'step' : undefined" @pointerenter="hoverStep">
          <Icon :name="icon" /><span>{{ label }}</span><i v-if="id === 'results' && run?.running" class="spinner" role="img" aria-label="Running" />
        </RouterLink>
      </nav>
    </div>
    <!-- Hidden, not removed: the choices, the plan and a live run stay while History is open. -->
    <BenchmarkRun ref="run" :hidden="history" :step="view" :data="data" :loading="loading" :reload="reload" />
    <BenchmarkHistory v-if="history" :running="run?.running ?? false" :resume="(id) => run!.resume(id)" />
  </div>
</template>
