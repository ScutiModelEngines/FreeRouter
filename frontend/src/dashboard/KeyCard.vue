<script setup lang="ts">
import { computed } from 'vue'
import type { Client } from '../api/api'
import RowActions from '../ui/RowActions.vue'
import { keyState, relative, when } from './util'

const props = defineProps<{ client: Client }>()
const emit = defineEmits<{ edit: []; rotate: []; revoke: [] }>()
const actions = [
  { id: 'edit', label: 'Edit', icon: 'edit', run: () => emit('edit') },
  { id: 'rotate', label: 'Rotate', icon: 'refresh', hint: 'Rotate: replace the key with a new one', run: () => emit('rotate') },
  { id: 'revoke', label: 'Revoke', icon: 'trash', danger: true, run: () => emit('revoke') },
]

const now = Date.now() / 1000
const state = computed(() => keyState(props.client, now))
/** The part of the key's life that is left, in percent. */
const left = computed(() => {
  const { created, expires } = props.client
  return expires ? Math.min(100, Math.max(0, (expires - now) / (expires - created) * 100)) : 100
})
</script>

<template>
  <article class="key-card" :data-tone="state.tone">
    <header>
      <span class="badge" aria-hidden="true">{{ [...client.name][0]?.toUpperCase() }}</span>
      <div class="titles">
        <h3 :title="client.name">{{ client.name }}</h3>
        <p class="small state"><span class="dot" />{{ state.text }}</p>
      </div>
      <RowActions class="actions" :name="client.name" :actions="actions" />
    </header>
    <dl>
      <div><dt>Last used</dt><dd :title="when(client.last_used, 'Never')">{{ client.last_used ? relative(client.last_used, now) : 'Never' }}</dd></div>
      <div><dt>Requests per minute</dt><dd>{{ client.rate ?? 'No limit' }}</dd></div>
    </dl>
    <footer class="small muted">
      <div class="life"><span :style="{ width: `${left}%` }" /></div>
      <p class="row spread">
        <span :title="when(client.created)">Created {{ new Date(client.created * 1000).toLocaleDateString(undefined, { dateStyle: 'medium' }) }}</span>
        <span v-if="client.expires" :title="when(client.expires)">{{ left ? 'Expires' : 'Expired' }} {{ relative(client.expires, now) }}</span>
        <span v-else>Never expires</span>
      </p>
    </footer>
  </article>
</template>

<style scoped>
.key-card { --tone: var(--positive); display: grid; gap: 16px; align-content: space-between; min-width: 0; padding: var(--gutter); border-radius: var(--radius); background: var(--surface); }
.key-card[data-tone=idle] { --tone: var(--muted); }
.key-card[data-tone=soon] { --tone: var(--accent); }
.key-card[data-tone=expired] { --tone: var(--error); }
header { display: flex; align-items: center; gap: 12px; min-width: 0; }
.badge { display: grid; place-items: center; width: 40px; height: 40px; flex: none; border-radius: var(--radius); background: color-mix(in srgb, var(--tone) 14%, transparent); color: var(--tone); font-size: 17px; font-weight: 650; }
.titles { flex: 1; min-width: 0; }
h3 { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 15px; }
.state { display: flex; align-items: center; gap: 6px; color: var(--tone); }
.dot { width: 6px; height: 6px; background: var(--tone); }
.actions { align-self: start; margin: -6px -6px 0 0; }
dl { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin: 0; }
dt { color: var(--muted); font-size: 12px; }
dd { margin: 0; font-size: 15px; font-weight: 600; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
footer { display: grid; gap: 8px; }
footer .row { flex-wrap: wrap; gap: 2px 12px; }
.life { height: 4px; border-radius: var(--radius); background: var(--hover); overflow: hidden; }
.life span { display: block; height: 100%; border-radius: var(--radius); background: var(--tone); }
@media (max-width: 767px) { .key-card { min-height: 190px; } .badge { display: none; } .actions { margin: -12px var(--icon-edge) 0 0; } }
</style>
