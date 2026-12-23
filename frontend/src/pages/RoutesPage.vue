<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import RouteTable from '../dashboard/RouteTable.vue'
import { useApi, usePoll } from '../dashboard/util'
import '../dashboard/pages.css'

const route = useRoute()
const kind = computed(() => route.params.view === 'cooldowns' ? 'cooldowns' : 'recent')
const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getOverview(signal), 15_000)
</script>

<template>
  <div class="page dash">
    <h2 class="sr-only">Routes</h2>
    <nav class="segmented" aria-label="Route lists">
      <RouterLink to="/dashboard/routes" :aria-current="kind === 'recent' ? 'page' : undefined">Recently used</RouterLink>
      <RouterLink to="/dashboard/routes/cooldowns" :aria-current="kind === 'cooldowns' ? 'page' : undefined">Active cooldowns</RouterLink>
    </nav>
    <p class="muted small">
      {{ kind === 'recent' ? 'The last 100 routes used, newest first.' : 'Routes that Smart routing skips until they reset, soonest first.' }}
      <template v-if="data">{{ kind === 'recent' ? data.recent_routes.length : data.cooldowns.length }} listed.</template>
    </p>
    <p v-if="error" class="dash-notice" role="alert">
      {{ data ? 'Refresh failed, showing older data.' : '' }} {{ error }}
      <button v-if="!data" class="secondary" type="button" @click="restart()">Retry</button>
    </p>
    <RouteTable v-if="data || !error" :kind="kind" :overview="data" />
    <p v-if="!data && !error" class="sr-only" role="status">Loading routes…</p>
  </div>
</template>

<style scoped>
.segmented { width: min(100%, 340px); }
</style>
