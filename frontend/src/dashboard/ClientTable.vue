<script setup lang="ts">
import type { Client } from '../api/api'
import { when } from './util'

defineProps<{ clients: Client[] }>()
</script>

<template>
  <p v-if="!clients.length" class="muted">No client keys yet.</p>
  <div v-else class="table-wrap" role="region" aria-label="Client keys" tabindex="0">
    <table class="phone-rows">
      <thead>
        <tr><th scope="col">Name</th><th scope="col">Last used</th></tr>
      </thead>
      <tbody>
        <tr v-for="client in clients" :key="client.id">
          <td>{{ client.name }}</td>
          <td>{{ when(client.last_used, 'Never') }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
