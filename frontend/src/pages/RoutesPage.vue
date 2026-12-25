<script setup lang="ts">
import { computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import RouteList from '../dashboard/RouteList.vue'
import { useApi, usePoll } from '../dashboard/util'
import PageNav from '../ui/PageNav.vue'
import StepNav from '../ui/StepNav.vue'
import { usePages } from '../ui/usePages'
import '../dashboard/pages.css'
import { useProblem } from '../notifications/problems'

const LISTS = [{ id: 'recent', label: 'Recently used', to: '/routes' }, { id: 'cooldowns', label: 'Active cooldowns', to: '/routes/cooldowns' }]

const route = useRoute()
const kind = computed(() => route.params.view === 'cooldowns' ? 'cooldowns' : 'recent')
const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getOverview(signal), 15_000)
useProblem(error, restart, () => !!data.value)

const PAGE_SIZE = 50
const total = computed(() => (kind.value === 'recent' ? data.value?.recent_routes : data.value?.cooldowns)?.length ?? 0)
const { page, offset } = usePages(() => total.value, PAGE_SIZE)
watch(kind, () => { page.value = 0 })
</script>

<template>
  <div class="page dash routes-page">
    <h2 class="sr-only">Routes</h2>
    <StepNav label="Route lists" :steps="LISTS" :current="kind" />
    <p class="muted small">
      {{ kind === 'recent' ? 'The last 100 routes used, newest first.' : 'Routes that Smart routing skips until they reset, soonest first.' }}
      <template v-if="data">{{ total }} listed.</template>
    </p>
    <p v-if="error && !data" class="muted">Not loaded.</p>
    <RouteList v-if="data || !error" :key="`${kind} ${page}`" :kind="kind" :overview="data" :limit="PAGE_SIZE" :offset="offset" />
    <PageNav v-model:page="page" :total="total" :size="PAGE_SIZE" />
    <p v-if="!data && !error" class="sr-only" role="status">Loading routes…</p>
  </div>
</template>

<style scoped>
/* Only the list scrolls. It ends at its last row when everything fits. */
.routes-page { display: flex; flex-direction: column; flex: 1 1 0; min-height: 0; }
</style>
