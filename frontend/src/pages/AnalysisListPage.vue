<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import BarList from '../analysis/BarList.vue'
import { LISTS } from '../analysis/list-info'
import type { ListKind } from '../analysis/list-info'
import { barsOf, loadNames } from '../analysis/lists'
import { RANGES, range } from '../analysis/range'
import type { AnalysisRange } from '../api/api'
import { useApi, usePoll } from '../dashboard/util'
import PhoneHead from '../shell/PhoneHead.vue'
import Icon from '../ui/Icon.vue'
import PageNav from '../ui/PageNav.vue'
import SelectMenu from '../ui/SelectMenu.vue'
import { usePages } from '../ui/usePages'
import '../dashboard/pages.css'
import '../analysis/analysis.css'
import RetryButton from '../ui/RetryButton.vue'

const props = defineProps<{ kind: ListKind }>()
const PAGE_SIZE = 50
const info = computed(() => LISTS[props.kind])

const api = useApi()
const { data, error, restart } = usePoll(async (signal) => {
  const asked = range.value
  const [analysis, names] = await Promise.all([api.getAnalysis(asked, signal, true), loadNames(api, signal)])
  return { range: asked, complete: analysis.complete, bars: barsOf(props.kind, analysis, names) }
}, 60_000)
const busy = computed(() => !error.value && data.value?.range !== range.value)
const total = computed(() => data.value?.bars.length ?? 0)
const { page, offset } = usePages(() => total.value, PAGE_SIZE)

function pick(next: string) {
  range.value = next as AnalysisRange
  page.value = 0
  void restart()
}

const list = ref<HTMLElement>()
watch(page, () => { if (list.value) list.value.scrollTop = 0 })
</script>

<template>
  <div class="page dash analysis analysis-list">
    <PhoneHead :title="info.title" :back="info.from" />
    <div class="analysis-bar">
      <RouterLink class="icon-button back" :to="info.from" aria-label="Back to Analysis" title="Back to Analysis"><Icon name="chevron" /></RouterLink>
      <div class="chart-title">
        <h2>{{ info.title }}</h2>
        <p class="muted small">{{ info.note }} <template v-if="data">{{ total }} listed.</template></p>
      </div>
      <SelectMenu :value="range" label="Time" :options="RANGES" @update:value="pick" />
    </div>
    <p v-if="error" class="dash-notice" role="alert">
      {{ data ? 'Refresh failed, showing older data.' : '' }} {{ error }}
      <RetryButton :retry="restart" />
    </p>
    <p v-if="data && !data.complete" class="muted small" role="status">Older requests are still being counted, so these numbers will grow.</p>
    <p v-if="data && !total" class="muted">Nothing recorded in this time</p>
    <div v-else-if="data" ref="list" class="list-scroll" :class="{ busy }" tabindex="0" role="region" :aria-label="info.title" :aria-busy="busy">
      <BarList :measure="info.measure" :bars="data.bars.slice(offset, offset + PAGE_SIZE)" :top="Math.max(...data.bars.map((bar) => bar.value))" />
    </div>
    <div v-else-if="!error" class="list-scroll" role="status">
      <span class="sr-only">Loading the list…</span>
      <div v-for="n in 8" :key="n" class="row-skeleton" />
    </div>
    <PageNav v-model:page="page" :total="total" :size="PAGE_SIZE" />
  </div>
</template>

<style scoped>
/* Only the list scrolls. It ends at its last row when everything fits. */
.analysis-list { display: flex; flex-direction: column; flex: 1 1 0; min-height: 0; }
.analysis-bar { flex: none; flex-wrap: nowrap; }
.back .icon { transform: rotate(180deg); }
.chart-title { flex: 1; }
.chart-title h2 { font-size: 17px; }
@media (max-width: 767px) { .back, .chart-title h2 { display: none; } }
.list-scroll { min-height: 120px; padding: 8px calc(var(--gutter) - var(--sb)) 8px var(--gutter); overflow-y: auto; scrollbar-gutter: stable; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); }
.busy { animation: freemodels-pulse 1.2s ease-in-out infinite; }
.row-skeleton { height: 52px; border-radius: var(--radius); background: var(--hover); animation: freemodels-pulse 1.2s ease-in-out infinite; }
.row-skeleton + .row-skeleton { margin-block-start: 8px; }
</style>
