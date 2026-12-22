<script setup lang="ts">
import ConnectionCard from '../dashboard/ConnectionCard.vue'
import LoginCard from '../dashboard/LoginCard.vue'
import { useApi, usePoll } from '../dashboard/util'
import '../dashboard/pages.css'

const api = useApi()
const { data: connections, error, restart } = usePoll((signal) => api.listConnections(signal))
</script>

<template>
  <div class="page dash">
    <h2 class="sr-only">Connections</h2>
    <p v-if="error" class="dash-notice" role="alert">{{ error }} <button class="secondary" type="button" @click="restart()">Retry</button></p>
    <div v-if="connections" class="dash-grid">
      <ConnectionCard v-for="connection in connections" :key="connection.id" :connection="connection" @changed="restart()" />
      <LoginCard />
    </div>
    <p v-else-if="!error" class="muted" role="status">Loading connections…</p>
  </div>
</template>
