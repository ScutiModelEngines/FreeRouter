<script setup lang="ts">
import { computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import RouteTable from '../dashboard/RouteTable.vue'
import { useApi, usePoll } from '../dashboard/util'
import PageNav from '../ui/PageNav.vue'
import { usePages } from '../ui/usePages'
import '../dashboard/pages.css'
import RetryButton from '../ui/RetryButton.vue'

const route = useRoute()
const kind = computed(() => route.params.view === 'cooldowns' ? 'cooldowns' : 'recent')
const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getOverview(signal), 15_000)

const PAGE_SIZE = 50
const total = computed(() => (kind.value === 'recent' ? data.value?.recent_routes : data.value?.cooldowns)?.length ?? 0)
const { page, offset } = usePages(() => total.value, PAGE_SIZE)
watch(kind, () => { page.value = 0 })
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
      <RetryButton v-if="!data" :retry="restart" />
    </p>
    <RouteTable v-if="data || !error" :key="`${kind} ${page}`" :kind="kind" :overview="data" :limit="PAGE_SIZE" :offset="offset" />
    <PageNav v-model:page="page" :total="total" :size="PAGE_SIZE" />
    <p v-if="!data && !error" class="sr-only" role="status">Loading routes…</p>
  </div>
</template>

<style scoped>
.segmented { flex: none; width: min(100%, 340px); }
@media (max-width: 767px) { .segmented { width: 100%; } }
/* Only the table scrolls. It ends at its last row when everything fits. */
.routes-page { display: flex; flex-direction: column; flex: 1 1 0; min-height: 0; }
.table-wrap { min-height: 120px; overflow-y: auto; scrollbar-gutter: stable; }
.table-wrap :deep(th) { position: sticky; top: 0; z-index: 2; background: var(--surface); box-shadow: inset 0 -1px var(--line); }
</style>
