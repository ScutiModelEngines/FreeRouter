<script setup lang="ts">
import type { Client } from '../api/api'
import Icon from '../ui/Icon.vue'
import { when } from './util'

defineProps<{ clients: Client[]; revocable?: boolean }>()
const emit = defineEmits<{ revoke: [client: Client] }>()
</script>

<template>
  <p v-if="!clients.length" class="muted">No client keys yet.</p>
  <div v-else class="table-wrap" role="region" aria-label="Client keys" tabindex="0">
    <table>
      <thead>
        <tr>
          <th scope="col">Name</th><th scope="col">Last used</th>
          <template v-if="revocable">
            <th scope="col">Created</th><th scope="col">Expires</th><th scope="col">Requests per minute</th>
            <th scope="col"><span class="sr-only">Actions</span></th>
          </template>
        </tr>
      </thead>
      <tbody>
        <tr v-for="client in clients" :key="client.id">
          <td>{{ client.name }}</td>
          <td>{{ when(client.last_used, 'Never') }}</td>
          <template v-if="revocable">
            <td>{{ when(client.created) }}</td>
            <td>{{ when(client.expires, 'Never') }}</td>
            <td>{{ client.rate ?? 'No limit' }}</td>
            <td>
              <button class="icon-button error" type="button" :aria-label="`Revoke ${client.name}`" title="Revoke" @click="emit('revoke', client)">
                <Icon name="trash" />
              </button>
            </td>
          </template>
        </tr>
      </tbody>
    </table>
  </div>
</template>
