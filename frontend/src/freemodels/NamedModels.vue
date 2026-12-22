<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { transportKey } from '../api/api'
import type { FreeModel } from '../api/api'
import { pressOnly } from '../ui/usePress'
import { errorText } from './constants'
import NamedGroup from './NamedGroup.vue'

const props = defineProps<{ models: FreeModel[]; loaded: boolean; loading: boolean }>()
const emit = defineEmits<{ open: [choice: FreeModel]; changed: [] }>()

const api = inject(transportKey)!
const pinning = ref('')
const error = ref('')

const groups = computed(() => [
  { title: 'Pinned named models', description: 'Quick access in your chat model picker.', skeletons: 4,
    choices: props.models.filter((item) => item.pinned), empty: 'No pinned named model. Pin one from the list of other models.' },
  { title: 'Other named models', description: 'Inspect routing or pin a model for quick access.', skeletons: 2,
    choices: props.models.filter((item) => !item.pinned), empty: 'Every named model is pinned.' },
])

async function togglePin(choice: FreeModel, event: Event) {
  if (pinning.value) return
  pressOnly(event.currentTarget as HTMLElement)
  pinning.value = choice.id
  error.value = ''
  try {
    await api.putFreeModelsPinned(choice.id, !choice.pinned)
    emit('changed')
  } catch (failure) {
    error.value = errorText(failure)
  } finally {
    pinning.value = ''
  }
}
</script>

<template>
  <p v-if="error" class="small error result-note" role="alert">{{ error }}</p>
  <div class="named-grid">
    <NamedGroup v-for="group in groups" :key="group.title" v-bind="group" :loaded="loaded" :loading="loading" :pinning="pinning"
      @open="emit('open', $event)" @pin="togglePin" />
  </div>
</template>
