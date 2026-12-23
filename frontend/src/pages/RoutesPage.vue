<script setup lang="ts">
import RouteTable from '../dashboard/RouteTable.vue'
import { useApi, usePoll } from '../dashboard/util'
import '../dashboard/pages.css'

defineProps<{ kind: 'recent' | 'cooldowns' }>()
const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getOverview(signal), 15_000)
</script>

<template>
  <div class="page dash">
    <h2 class="sr-only">{{ kind === 'recent' ? 'Recently used routes' : 'Active cooldowns' }}</h2>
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
