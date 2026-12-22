<script setup lang="ts">
import { ref, useId, watch } from 'vue'
import AppDialog from '../ui/AppDialog.vue'
import { errorText } from './util'

const props = defineProps<{ open: boolean; title: string; action: string; work: () => Promise<void> }>()
const emit = defineEmits<{ 'update:open': [open: boolean] }>()

const titleId = useId()
const busy = ref(false)
const error = ref('')
watch(() => props.open, () => { error.value = '' })

async function confirm() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await props.work()
    emit('update:open', false)
  } catch (caught) {
    error.value = errorText(caught)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <AppDialog :open="open" :labelledby="titleId" :dismissible="!busy" @update:open="emit('update:open', $event)">
    <h2 :id="titleId">{{ title }}</h2>
    <p><slot /></p>
    <p class="field-error" role="alert">{{ error }}</p>
    <div class="dialog-actions">
      <button class="secondary" type="button" data-close autofocus :disabled="busy" @click="emit('update:open', false)">Cancel</button>
      <button class="error" type="button" :aria-disabled="busy || undefined" :aria-busy="busy" @click="confirm">{{ action }}</button>
    </div>
  </AppDialog>
</template>
