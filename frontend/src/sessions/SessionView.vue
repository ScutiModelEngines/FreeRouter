<script setup lang="ts">
import { onUnmounted, ref, shallowRef } from 'vue'
import type { SessionDetail, TurnLabel } from '../api/api'
import ConfirmDialog from '../dashboard/ConfirmDialog.vue'
import { errorText, useApi, when } from '../dashboard/util'
import { useProblem } from '../notifications/problems'
import Icon from '../ui/Icon.vue'
import { LABELS, turnCount } from './format'
import TurnCard from './TurnCard.vue'

/** Keyed by id in the parent, so one instance shows one session. */
const props = defineProps<{ id: string }>()
const emit = defineEmits<{ labels: [id: string, labels: Record<TurnLabel, number>]; deleted: [id: string] }>()

const api = useApi()
const session = shallowRef<SessionDetail>()
const error = ref('')
const deleting = ref(false)
const controller = new AbortController()
onUnmounted(() => controller.abort())

async function load() {
  try {
    const next = await api.getSession(props.id, controller.signal)
    if (controller.signal.aborted) return
    session.value = next
    error.value = ''
  } catch (failure) {
    if (!controller.signal.aborted) error.value = errorText(failure)
  }
}
void load()
useProblem(error, async () => { await load(); return !error.value })

function labelled(turnId: string, label: TurnLabel | null, note: string | null) {
  const current = session.value!
  const items = current.items.map((item) => (item.id === turnId ? { ...item, label, note } : item))
  const labels = Object.fromEntries(LABELS.map(([value]) => [value, items.filter((item) => item.label === value).length])) as Record<TurnLabel, number>
  session.value = { ...current, items, labels }
  emit('labels', props.id, labels)
}

async function remove() {
  await api.deleteSession(props.id)
  emit('deleted', props.id)
}
</script>

<template>
  <header class="head">
    <RouterLink to="/sessions" class="icon-button back" aria-label="Back to the list" title="Back to the list"><Icon name="chevron" /></RouterLink>
    <slot name="lead" />
    <div class="title">
      <template v-if="session">
        <h3 :title="session.session_id">{{ session.session_id || 'Session without an ID' }}</h3>
        <p class="small muted">{{ session.client }} · started {{ when(session.started_at) }} · {{ turnCount(session.turns) }}</p>
      </template>
      <template v-else-if="!error"><span class="dash-value wide" /><span class="dash-value wide" /></template>
    </div>
    <button class="icon-button error" type="button" aria-label="Delete session" title="Delete session" :disabled="!session" @click="deleting = true">
      <Icon name="trash" />
    </button>
  </header>
  <div class="turns">
    <p v-if="error" class="muted">Not loaded.</p>
    <TurnCard v-for="turn in session?.items" :key="turn.id" :turn="turn" @labelled="(label, note) => labelled(turn.id, label, note)" />
    <div v-if="!session && !error" role="status" aria-label="Loading session" class="skeletons">
      <div class="skeleton mine" /><div class="skeleton" /><div class="skeleton mine" /><div class="skeleton" />
    </div>
  </div>
  <ConfirmDialog v-model:open="deleting" title="Delete this session?" action="Delete" :work="remove">
    Its turns, labels and notes are removed. This cannot be undone.
  </ConfirmDialog>
</template>

<style scoped>
.head { display: flex; align-items: center; gap: 8px; flex: none; min-height: 56px; padding: 8px 8px 8px var(--gutter); border-bottom: 1px solid var(--line); }
.title { flex: 1; display: grid; gap: 2px; min-width: 0; }
.title h3 { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.title .dash-value { margin-block: 4px; }
.back { display: none; }
.back .icon { rotate: 180deg; }
.turns { flex: 1; min-height: 0; overflow-y: auto; scrollbar-gutter: stable; padding: 0 calc(var(--gutter) - var(--sb)) 0 var(--gutter); background: var(--panel); }
.skeletons { display: grid; gap: 16px; padding-block: 20px; }
.skeleton { width: 70%; height: 96px; border-radius: var(--radius); background: var(--surface); animation: freemodels-pulse 1.2s ease-in-out infinite; }
.skeleton.mine { width: 45%; height: 48px; justify-self: end; }
@media (max-width: 899px) and (orientation: landscape), (max-width: 767px) {
  .head { padding-inline-start: 8px; }
  .back { display: inline-grid; }
}
@media (max-width: 767px) { .back { display: none; } .head { padding-inline-start: var(--gutter); } .turns { background: none; } }
@media (max-height: 480px) { .turns { flex: none; overflow: visible; } }
</style>
