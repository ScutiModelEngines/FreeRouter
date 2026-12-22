<script setup lang="ts">
import { ref } from 'vue'
import type { Client } from '../api/api'
import ClientTable from '../dashboard/ClientTable.vue'
import ConfirmDialog from '../dashboard/ConfirmDialog.vue'
import NewKeyDialog from '../dashboard/NewKeyDialog.vue'
import { useApi, usePoll } from '../dashboard/util'
import '../dashboard/pages.css'

const api = useApi()
const { data: clients, error, restart } = usePoll((signal) => api.listClients(signal))
const creating = ref(false)
const revoking = ref(false)
const target = ref<Client>()

function ask(client: Client) {
  target.value = client
  revoking.value = true
}
async function revoke() {
  await api.deleteClient(target.value!.id)
  void restart()
}
</script>

<template>
  <div class="page dash">
    <div class="dash-head end">
      <h2 class="sr-only">Client keys</h2>
      <button class="primary" type="button" @click="creating = true">New key</button>
    </div>
    <p v-if="error" class="dash-notice" role="alert">{{ error }} <button class="secondary" type="button" @click="restart()">Retry</button></p>
    <ClientTable v-if="clients" :clients="clients" revocable @revoke="ask" />
    <p v-else-if="!error" class="muted" role="status">Loading keys…</p>

    <NewKeyDialog v-model:open="creating" @created="restart()" />
    <ConfirmDialog v-model:open="revoking" title="Revoke this key?" action="Revoke" :work="revoke">
      “{{ target?.name }}” stops working at once. This cannot be undone.
    </ConfirmDialog>
  </div>
</template>
