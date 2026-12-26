<script setup lang="ts">
import { nextTick, ref, useId, watch } from 'vue'
import type { Backup } from '../api/api'
import { errorText, useApi } from '../dashboard/util'
import AppDialog from '../ui/AppDialog.vue'
import PasswordField from '../ui/PasswordField.vue'
import { press } from '../ui/usePress'

const props = defineProps<{ open: boolean; backup?: Backup }>()
const emit = defineEmits<{ 'update:open': [open: boolean]; saved: [] }>()

const api = useApi()
const id = useId()
const password = ref('')
const error = ref('')
const busy = ref(false)
const button = ref<HTMLButtonElement>()
const field = ref<InstanceType<typeof PasswordField>>()
watch(() => props.open, async (open) => {
  password.value = error.value = ''
  if (!open) return
  await nextTick()
  field.value?.focus()
}, { flush: 'post' })

function saveFile(blob: Blob, name: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
}

async function submit() {
  if (busy.value) return
  error.value = password.value ? '' : 'Enter the password.'
  if (error.value) return
  busy.value = true
  const { name } = props.backup!
  const result = await press(button.value!, async () => saveFile(await api.downloadBackup(name, password.value), `freerouter-backup-${name}.zip`),
    { lazy: true, loading: 'Preparing', done: 'Saved' })
  busy.value = false
  if (result?.ok) {
    emit('update:open', false)
    emit('saved')
  } else if (result) {
    error.value = errorText(result.error)
    await nextTick()
    field.value?.focus()
  }
}
</script>

<template>
  <AppDialog :open="open" :labelledby="`${id}-title`" :dismissible="!busy" @update:open="emit('update:open', $event)">
    <form class="fields" novalidate @submit.prevent="submit">
      <h2 :id="`${id}-title`">Download this backup?</h2>
      <p>Keep the file private. It is not encrypted, and it opens every saved key.</p>
      <div class="connections-field">
        <label class="connections-label" :for="`${id}-password`">Admin password</label>
        <PasswordField :id="`${id}-password`" ref="field" v-model="password" autocomplete="current-password" :aria-invalid="!!error" :aria-describedby="`${id}-error`" />
        <span :id="`${id}-error`" class="field-error" role="alert">{{ error }}</span>
      </div>
      <div class="dialog-actions">
        <button class="secondary" type="button" data-close :disabled="busy" @click="emit('update:open', false)">Cancel</button>
        <button ref="button" class="primary" type="submit" :data-widest="'Preparing...\nFailed'">Download</button>
      </div>
    </form>
  </AppDialog>
</template>

<style scoped>
p { margin: 0; }
.field-error { min-height: 1.55em; }
</style>
