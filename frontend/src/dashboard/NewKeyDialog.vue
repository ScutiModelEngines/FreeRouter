<script setup lang="ts">
import { reactive, ref, useId, watch } from 'vue'
import type { ClientFields } from '../api/api'
import AppDialog from '../ui/AppDialog.vue'
import CopyButton from '../ui/CopyButton.vue'
import { errorText, useApi } from './util'

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ 'update:open': [open: boolean]; created: [] }>()

const api = useApi()
const id = useId()
const form = reactive({ name: '', rate: '', days: '' })
const errors = reactive({ name: '', rate: '', days: '', server: '' })
const busy = ref(false)
/** The new key, held only while its dialog is open. */
const token = ref('')

function reset() {
  Object.assign(form, { name: '', rate: '', days: '' })
  Object.assign(errors, { name: '', rate: '', days: '', server: '' })
  token.value = ''
}
watch(() => props.open, reset)

// autofocus only acts when the dialog opens, so the key view takes focus itself.
const done = ref<HTMLButtonElement>()
watch(token, () => done.value?.focus(), { flush: 'post' })

const optional = (value: string) => value.trim() === '' || /^[1-9]\d{0,5}$/.test(value.trim())

async function create() {
  if (busy.value) return
  errors.name = form.name.trim() ? '' : 'Enter a name.'
  errors.rate = optional(form.rate) ? '' : 'Enter a whole number above 0, or leave it empty.'
  errors.days = optional(form.days) ? '' : 'Enter a whole number above 0, or leave it empty.'
  errors.server = ''
  if (errors.name || errors.rate || errors.days) return
  const fields: ClientFields = { name: form.name.trim() }
  if (form.rate.trim()) fields.rate = Number(form.rate)
  if (form.days.trim()) fields.expires_days = Number(form.days)
  busy.value = true
  try {
    token.value = (await api.createClient(fields)).token
    emit('created')
  } catch (caught) {
    errors.server = errorText(caught)
  } finally {
    busy.value = false
  }
}

function close() {
  token.value = ''
  emit('update:open', false)
}

const select = (event: FocusEvent) => (event.target as HTMLInputElement).select()
</script>

<template>
  <!-- Not dismissible while the key shows: it cannot be shown again. -->
  <AppDialog :open="open" :labelledby="`${id}-title`" :dismissible="!token && !busy" @update:open="emit('update:open', $event)">
    <template v-if="token">
      <h2 :id="`${id}-title`">Copy the new key</h2>
      <p>It is shown only now.</p>
      <div class="key">
        <input class="mono" readonly aria-label="New client key" :value="token" @focus="select">
        <CopyButton label="Copy key" :get-text="() => token" />
      </div>
      <div class="dialog-actions">
        <button ref="done" class="primary" type="button" @click="close">Done</button>
      </div>
    </template>
    <form v-else class="fields" novalidate @submit.prevent="create">
      <h2 :id="`${id}-title`">New client key</h2>
      <label>Name
        <input v-model="form.name" autofocus autocomplete="off" :aria-invalid="!!errors.name" :aria-describedby="`${id}-name`">
        <span :id="`${id}-name`" class="field-error">{{ errors.name }}</span>
      </label>
      <label>Requests per minute (optional)
        <input v-model="form.rate" inputmode="numeric" autocomplete="off" :aria-invalid="!!errors.rate" :aria-describedby="`${id}-rate`">
        <span :id="`${id}-rate`" class="field-error">{{ errors.rate }}</span>
      </label>
      <label>Expires after days (optional)
        <input v-model="form.days" inputmode="numeric" autocomplete="off" :aria-invalid="!!errors.days" :aria-describedby="`${id}-days`">
        <span :id="`${id}-days`" class="field-error">{{ errors.days }}</span>
      </label>
      <p class="field-error" role="alert">{{ errors.server }}</p>
      <div class="dialog-actions">
        <button class="secondary" type="button" data-close :disabled="busy" @click="close">Cancel</button>
        <button class="primary" type="submit" :aria-disabled="busy || undefined" :aria-busy="busy">Create key</button>
      </div>
    </form>
  </AppDialog>
</template>

<style scoped>
.key { position: relative; margin-top: 8px; }
.key input { width: 100%; padding: 10px 44px 10px 12px; }
</style>
