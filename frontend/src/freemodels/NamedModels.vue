<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import { transportKey } from '../api/api'
import type { FreeModel } from '../api/api'
import AppDialog from '../ui/AppDialog.vue'
import Icon from '../ui/Icon.vue'
import { pressOnly } from '../ui/usePress'
import { errorText } from './constants'
import EvidenceForm from './EvidenceForm.vue'
import NamedGroup from './NamedGroup.vue'

const props = defineProps<{ models: FreeModel[]; loaded: boolean; loading: boolean }>()
const emit = defineEmits<{ open: [choice: FreeModel]; changed: [] }>()

const api = inject(transportKey)!
const pinning = ref('')
const adding = ref(false)
const opened = ref(0) // a new key gives every opening an empty form
const error = ref('')

const MAX_PINNED = 20 // the server enforces it, see pinned.py
// A move shows at once, before the server answers; fresh data replaces it.
const moved = ref<Record<string, boolean>>({})
watch(() => props.models, () => { moved.value = {} })
const models = computed(() => props.models.map((item) => (item.id in moved.value ? { ...item, pinned: moved.value[item.id] } : item)))
const full = computed(() => models.value.filter((item) => item.pinned).length >= MAX_PINNED)
const dragged = ref<FreeModel>()

const groups = computed(() => [
  { title: 'Pinned named models', description: `Quick access in your chat model picker. Drag models here or out. ${MAX_PINNED} at most.`, size: 10,
    pinned: true, choices: models.value.filter((item) => item.pinned), empty: 'No pinned named model. Drag or pin one from the list of other models.' },
  { title: 'Other named models', description: 'Inspect routing or pin a model for quick access.', size: 20,
    pinned: false, choices: models.value.filter((item) => !item.pinned), empty: 'Every named model is pinned.' },
])

const accepts = (pinned: boolean) => !!dragged.value && !pinning.value && dragged.value.pinned !== pinned && !(pinned && full.value)

async function setPinned(choice: FreeModel, pinned: boolean) {
  if (pinning.value || (pinned && full.value)) return
  pinning.value = choice.id
  moved.value = { ...moved.value, [choice.id]: pinned }
  error.value = ''
  try {
    await api.putFreeModelsPinned(choice.id, pinned)
    emit('changed')
  } catch (failure) {
    delete moved.value[choice.id]
    error.value = errorText(failure)
  } finally {
    pinning.value = ''
  }
}

function add() {
  opened.value++
  adding.value = true
}

function togglePin(choice: FreeModel, event: Event) {
  pressOnly(event.currentTarget as HTMLElement)
  void setPinned(choice, !choice.pinned)
}

function drop(pinned: boolean) {
  const choice = dragged.value
  dragged.value = undefined // the dragged tile moves away, so it may never report dragend
  if (choice) void setPinned(choice, pinned)
}
</script>

<template>
  <p v-if="error" class="small error result-note" role="alert">{{ error }}</p>
  <div class="named-grid">
    <NamedGroup v-for="group in groups" :key="group.title" v-bind="group" :loaded="loaded" :loading="loading" :pinning="pinning" :full="full"
      :droppable="accepts(group.pinned)" @open="emit('open', $event)" @pin="togglePin" @drag="dragged = $event" @drop-model="drop(group.pinned)">
      <button v-if="!group.pinned" class="icon-button" type="button" aria-label="Add route evidence" title="Add route evidence"
        aria-haspopup="dialog" @click="add"><Icon name="plus" /></button>
    </NamedGroup>
  </div>
  <AppDialog v-model:open="adding" labelledby="evidence-title">
    <div class="evidence-head">
      <h2 id="evidence-title">Add route evidence</h2>
      <button type="button" class="icon-button" aria-label="Close" title="Close" @click="adding = false"><Icon name="close" /></button>
    </div>
    <EvidenceForm :key="opened" @saved="emit('changed')" />
  </AppDialog>
</template>

<style scoped>
.evidence-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-block-end: 12px; }
.evidence-head h2 { margin: 0; }
@media (min-width: 768px) {
  .named-grid { display: flex; flex-direction: column; align-items: stretch; }
  .named-grid > :last-child { display: flex; flex-direction: column; flex: 1 1 320px; min-height: 320px; contain: size; }
  .named-grid > :last-child :deep(.freemodels-named-models) { flex: 1; min-height: 0; align-content: start; overflow-y: auto; scrollbar-gutter: stable; }
}
</style>
