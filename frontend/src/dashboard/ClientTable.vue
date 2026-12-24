<script setup lang="ts">
import type { Client } from '../api/api'
import DataTable from '../ui/DataTable.vue'
import type { Column } from '../ui/columns'
import { keyState, when } from './util'

defineProps<{ clients: Client[] }>()
const COLUMNS: Column<Client>[] = [
  { id: 'name', label: 'Name', width: 150, text: (client) => client.name },
  { id: 'used', label: 'Last used', width: 184, text: (client) => when(client.last_used, 'Never') },
  { id: 'state', label: 'Status', width: 120, text: (client) => keyState(client).text },
  { id: 'rate', label: 'Requests per minute', width: 150, text: (client) => client.rate ?? 'No limit' },
  { id: 'created', label: 'Created', width: 184, text: (client) => when(client.created) },
  { id: 'expires', label: 'Expires', width: 184, text: (client) => when(client.expires, 'Never') },
]
</script>

<template>
  <p v-if="!clients.length" class="muted">No client keys yet.</p>
  <DataTable v-else label="Client keys" :columns="COLUMNS" :rows="clients" :row-key="(client) => client.id" />
</template>
