<script setup lang="ts">
import { onUnmounted, ref, shallowRef } from 'vue'
import type { SessionDetail, TurnLabel } from '../api/api'
import ConfirmDialog from '../dashboard/ConfirmDialog.vue'
import { errorText, useApi, when } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import { LABELS } from './format'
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
  error.value = ''
  try {
    const next = await api.getSession(props.id, controller.signal)
    if (!controller.signal.aborted) session.value = next
  } catch (failure) {
    if (!controller.signal.aborted) error.value = errorText(failure)
  }
}
void load()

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
  <p v-if="error" class="dash-notice" role="alert">{{ error }} <button class="secondary" type="button" @click="load">Retry</button></p>
  <template v-else-if="session">
    <div class="row spread">
      <div class="title">
        <h3>{{ session.session_id || 'Session without an ID' }}</h3>
        <p class="small muted">{{ session.client }} · started {{ when(session.started_at) }} · {{ session.turns }} turns</p>
      </div>
      <button class="icon-button error" type="button" aria-label="Delete session" title="Delete session" @click="deleting = true">
        <Icon name="trash" />
      </button>
    </div>
    <TurnCard v-for="turn in session.items" :key="turn.id" :turn="turn" @labelled="(label, note) => labelled(turn.id, label, note)" />
    <ConfirmDialog v-model:open="deleting" title="Delete this session?" action="Delete" :work="remove">
      Its turns, labels and notes are removed. This cannot be undone.
    </ConfirmDialog>
  </template>
  <div v-else role="status" aria-label="Loading session" class="skeletons">
    <span class="spinner" />
    <div class="skeleton" /><div class="skeleton tall" /><div class="skeleton tall" />
  </div>
</template>

<style scoped>
.title { min-width: 0; overflow-wrap: anywhere; }
.skeletons { display: grid; gap: 12px; }
.skeleton { height: 48px; border-radius: var(--radius); background: var(--panel); animation: pulse 1.2s ease-in-out infinite alternate; }
.skeleton.tall { height: 180px; }
@keyframes pulse { to { opacity: .45; } }
</style>
