<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import RouteTable from '../dashboard/RouteTable.vue'
import { useApi, usePoll } from '../dashboard/util'
import '../dashboard/pages.css'

const route = useRoute()
const kind = computed(() => route.params.view === 'cooldowns' ? 'cooldowns' : 'recent')
const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getOverview(signal), 15_000)

const PAGE_SIZE = 50
const total = computed(() => (kind.value === 'recent' ? data.value?.recent_routes : data.value?.cooldowns)?.length ?? 0)
const pages = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))
const wanted = ref(0)
/** A refresh can shorten the list below the page in view. */
const page = computed(() => Math.min(wanted.value, pages.value - 1))
const offset = computed(() => page.value * PAGE_SIZE)
watch(kind, () => { wanted.value = 0 })
</script>

<template>
  <div class="page dash routes-page">
    <h2 class="sr-only">Routes</h2>
    <nav class="segmented" aria-label="Route lists">
      <RouterLink to="/routes" :aria-current="kind === 'recent' ? 'page' : undefined">Recently used</RouterLink>
      <RouterLink to="/routes/cooldowns" :aria-current="kind === 'cooldowns' ? 'page' : undefined">Active cooldowns</RouterLink>
    </nav>
    <p class="muted small">
      {{ kind === 'recent' ? 'The last 100 routes used, newest first.' : 'Routes that Smart routing skips until they reset, soonest first.' }}
      <template v-if="data">{{ total }} listed.</template>
    </p>
    <p v-if="error" class="dash-notice" role="alert">
      {{ data ? 'Refresh failed, showing older data.' : '' }} {{ error }}
      <button v-if="!data" class="secondary" type="button" @click="restart()">Retry</button>
    </p>
    <RouteTable v-if="data || !error" :key="`${kind} ${page}`" :kind="kind" :overview="data" :limit="PAGE_SIZE" :offset="offset" />
    <nav v-if="pages > 1" class="pager" aria-label="Pages">
      <button class="secondary" type="button" :disabled="page === 0" @click="wanted = page - 1">Previous</button>
      <span class="muted small number" role="status">{{ offset + 1 }}–{{ Math.min(offset + PAGE_SIZE, total) }} of {{ total }}</span>
      <button class="secondary" type="button" :disabled="page === pages - 1" @click="wanted = page + 1">Next</button>
    </nav>
    <p v-if="!data && !error" class="sr-only" role="status">Loading routes…</p>
  </div>
</template>

<style scoped>
.segmented { flex: none; width: min(100%, 340px); }
/* Only the table scrolls. It ends at its last row when everything fits. */
.routes-page { display: flex; flex-direction: column; flex: 1 1 0; min-height: 0; }
.pager { display: flex; flex: none; align-items: center; justify-content: space-between; gap: 8px; }
.table-wrap { min-height: 120px; overflow-y: auto; scrollbar-gutter: stable; }
.table-wrap :deep(th) { position: sticky; top: 0; z-index: 1; background: var(--surface); box-shadow: inset 0 -1px var(--line); }
</style>
