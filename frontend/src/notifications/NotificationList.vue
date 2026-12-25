<script setup lang="ts">
import { computed, ref } from 'vue'
import type { AppNotification } from '../api/api'
import { errorText, relative, useApi, when } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import RetryButton from '../ui/RetryButton.vue'
import { press } from '../ui/usePress'
import { problems } from './problems'
import { shown } from './text'

const props = defineProps<{ items?: AppNotification[]; error: string; restart: () => Promise<boolean> }>()
const emit = defineEmits<{ leave: [] }>()

const api = useApi()
const trash = ref<HTMLButtonElement>()
const clearError = ref('')
const rows = computed(() => props.items?.map((item) => ({ item, look: shown(item) })))

async function clear() {
  clearError.value = ''
  const result = await press(trash.value!, () => api.putNotifications(props.items![0].at, true), { lazy: true, tip: 'Cleared' })
  if (!result) return
  if (result.ok) await props.restart()
  else clearError.value = errorText(result.error)
}
</script>

<template>
  <div class="head">
    <h2>Notifications</h2>
    <button ref="trash" type="button" class="icon-button" aria-label="Clear all" title="Clear all" :disabled="!items?.length" @click="clear"><Icon name="trash" /></button>
  </div>
  <p v-if="clearError" class="note error" role="alert">{{ clearError }}</p>
  <ul v-if="problems.length || rows?.length">
    <li v-for="problem in problems" :key="problem.text" class="entry">
      <Icon name="info" class="bad" />
      <span class="copy"><strong>{{ problem.text }}</strong><span v-if="problem.stale" class="small muted">Showing older data.</span></span>
      <RetryButton v-if="problem.retry" :retry="problem.retry" />
    </li>
    <li v-for="{ item, look } in rows" :key="item.kind + item.at">
      <RouterLink class="entry" :to="look.to" @click="emit('leave')">
        <Icon :name="look.icon" :class="look.tone" />
        <span class="copy"><strong>{{ look.title }}</strong><span class="small muted">{{ look.detail }} · <span :title="when(item.at)">{{ relative(item.at) }}</span></span></span>
        <span v-if="item.unread" class="new" role="img" aria-label="New" />
      </RouterLink>
    </li>
  </ul>
  <p v-else-if="!items && error" class="note error" role="alert">{{ error }} <RetryButton :retry="restart" /></p>
  <p v-else-if="!items" class="note row muted" role="status"><span class="spinner" /> Loading…</p>
  <p v-else class="note muted">No notifications.</p>
</template>

<style scoped>
.head { display: flex; align-items: center; justify-content: space-between; min-height: 44px; padding: 6px 6px 6px var(--gutter); border-bottom: 1px solid var(--line); }
h2 { margin: 0; }
.note { padding: 16px var(--gutter); }
ul { max-height: min(420px, 60vh); margin: 0; padding: 4px 0; overflow-y: auto; scrollbar-gutter: stable; list-style: none; }
li + li { border-top: 1px solid var(--line); }
.entry { display: flex; align-items: flex-start; gap: 12px; min-height: 44px; padding: 10px calc(var(--gutter) - var(--sb)) 10px var(--gutter); border-radius: 0; color: var(--text); text-decoration: none; }
a:hover { background: var(--hover); }
a:active { background: var(--pressed-bg); }
a:focus-visible { outline-offset: -2px; }
.entry > .icon { margin-block-start: 2px; color: var(--muted); }
.entry > .icon.bad { color: var(--error); }
.entry > .icon.good { color: var(--positive); }
.copy { display: grid; flex: 1; min-width: 0; overflow-wrap: anywhere; }
.new { width: 8px; height: 8px; flex: none; margin-block-start: 7px; border-radius: 50%; background: var(--accent); }
/* In the sheet, which scrolls by itself. */
@media (max-width: 767px) { .head { padding-inline-end: calc(var(--gutter) + var(--icon-edge)); } ul { max-height: none; overflow: visible; } }
</style>
