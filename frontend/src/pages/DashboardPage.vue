<script setup lang="ts">
import ClientTable from '../dashboard/ClientTable.vue'
import ProviderTile from '../dashboard/ProviderTile.vue'
import RouteSummary from '../dashboard/RouteSummary.vue'
import { useApi, usePoll } from '../dashboard/util'
import '../dashboard/pages.css'

const api = useApi()
const { data, error, restart } = usePoll(async (signal) => {
  const [overview, clients] = await Promise.all([api.getOverview(signal), api.listClients(signal)])
  return { overview, clients }
}, 15_000)
</script>

<template>
  <div class="page dash">
    <div class="dash-head">
      <h2>Providers</h2>
      <!-- Always laid out, so a failed refresh moves nothing. -->
      <p class="dash-notice small" role="status">
        <template v-if="error">{{ data ? 'Refresh failed, showing older data.' : '' }} {{ error }}</template>
      </p>
    </div>
    <template v-if="data">
      <div class="dash-grid">
        <ProviderTile v-for="provider in data.overview.providers" :key="provider.id" :provider="provider" />
      </div>
      <RouteSummary :overview="data.overview" />
      <section class="connections-card">
        <h3>Client keys</h3>
        <ClientTable :clients="data.clients" />
      </section>
    </template>
    <div v-else-if="error"><button class="secondary" type="button" @click="restart()">Retry</button></div>
    <p v-else class="muted" role="status">Loading the dashboard…</p>
  </div>
</template>
