<script setup lang="ts">
import { ref } from 'vue'
import type { Connection, ConnectionAccount } from '../api/api'
import Icon from '../ui/Icon.vue'
import ConfirmDialog from './ConfirmDialog.vue'
import { useApi } from './util'

const props = defineProps<{ connection?: Connection }>()
const emit = defineEmits<{ changed: [] }>()

const api = useApi()
const removing = ref(false)
const target = ref<ConnectionAccount>()

function ask(account: ConnectionAccount) {
  target.value = account
  removing.value = true
}
async function remove() {
  await api.removeAccount(props.connection!.id, target.value!.id)
  emit('changed')
}
</script>

<template>
  <ul class="accounts" aria-label="Saved accounts" tabindex="0">
    <li v-for="account in connection?.accounts" :key="account.id">
      <span class="name" :title="account.name">{{ account.name }}</span>
      <span class="small muted">{{ account.resting ? 'At its limit' : 'Ready' }}</span>
      <button class="icon-button error" type="button" :aria-label="`Remove ${account.name}`" title="Remove" @click="ask(account)"><Icon name="trash" /></button>
    </li>
    <li v-if="!connection?.accounts.length" class="small muted">No key is saved yet.</li>
  </ul>
  <ConfirmDialog v-model:open="removing" title="Remove this account?" action="Remove account" :work="remove">
    FreeRouter forgets the key of {{ target?.name }} for {{ connection?.label }}.
  </ConfirmDialog>
</template>

<style scoped>
/* Room for three rows, so the dialog keeps its size when an account comes or goes. */
.accounts { display: grid; align-content: start; height: 132px; margin: 0; margin-inline-end: calc(-1 * var(--sb)); padding: 0; overflow-y: auto; scrollbar-gutter: stable; list-style: none; }
li { display: flex; align-items: center; gap: 8px; min-width: 0; min-height: 44px; }
li + li { border-top: 1px solid var(--line); }
.name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
