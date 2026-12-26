<script setup lang="ts">
import { reactive, ref, useId, watch } from 'vue'
import type { Client, ClientChanges, NewClient } from '../api/api'
import AppDialog from '../ui/AppDialog.vue'
import { press } from '../ui/usePress'
import { errorText, useApi } from './util'

/** Edits `client`, or makes a new key without one. */
const props = defineProps<{ open: boolean; client?: Client }>()
const emit = defineEmits<{ 'update:open': [open: boolean]; created: [key: NewClient]; saved: [] }>()

const api = useApi()
const id = useId()
const form = reactive({ name: '', rate: '', days: '' })
const errors = reactive({ name: '', rate: '', days: '', server: '' })
const busy = ref(false)
const submit = ref<HTMLButtonElement>()
let before = { ...form }

const daysLeft = (expires?: number) => expires ? String(Math.max(0, Math.ceil((expires - Date.now() / 1000) / 86400))) : ''
watch(() => props.open, (open) => {
  if (!open) return
  const { client } = props
  before = { name: client?.name ?? '', rate: String(client?.rate ?? ''), days: daysLeft(client?.expires) }
  Object.assign(form, before)
  Object.assign(errors, { name: '', rate: '', days: '', server: '' })
})

const optional = (value: string) => value.trim() === '' || /^[1-9]\d{0,5}$/.test(value.trim())
const amount = (value: string) => value.trim() ? Number(value) : null

async function save() {
  if (busy.value) return
  // The days shown are rounded, so an untouched field must not move the expiry.
  const daysChanged = form.days.trim() !== before.days
  errors.name = form.name.trim() ? '' : 'Enter a name.'
  errors.rate = optional(form.rate) ? '' : 'Enter a whole number above 0, or leave it empty.'
  errors.days = !daysChanged || optional(form.days) ? '' : 'Enter a whole number above 0, or leave it empty.'
  errors.server = ''
  if (errors.name || errors.rate || errors.days) return
  const fields: ClientChanges & { name: string } = { name: form.name.trim(), rate: amount(form.rate) }
  if (daysChanged) fields.expires_days = amount(form.days)
  busy.value = true
  const result = await press(submit.value!, async () => {
    if (props.client) {
      await api.updateClient(props.client.id, fields)
      emit('saved')
    } else emit('created', await api.createClient(fields))
    emit('update:open', false)
  }, { lazy: true, ...(props.client ? { loading: 'Saving', done: 'Saved' } : { loading: 'Creating', done: 'Created' }) })
  if (result && !result.ok) errors.server = errorText(result.error)
  busy.value = false
}
</script>

<template>
  <AppDialog :open="open" :labelledby="`${id}-title`" :dismissible="!busy" @update:open="emit('update:open', $event)">
    <form class="fields" novalidate @submit.prevent="save">
      <h2 :id="`${id}-title`">{{ client ? 'Edit key' : 'New client key' }}</h2>
      <label>Name
        <input v-model="form.name" autofocus autocomplete="off" maxlength="100" :aria-invalid="!!errors.name" :aria-describedby="`${id}-name`">
        <span :id="`${id}-name`" class="field-error">{{ errors.name }}</span>
      </label>
      <label>Requests per minute (empty: no limit)
        <input v-model="form.rate" inputmode="numeric" autocomplete="off" :aria-invalid="!!errors.rate" :aria-describedby="`${id}-rate`">
        <span :id="`${id}-rate`" class="field-error">{{ errors.rate }}</span>
      </label>
      <label>Days from today until it expires (empty: never)
        <input v-model="form.days" inputmode="numeric" autocomplete="off" :aria-invalid="!!errors.days" :aria-describedby="`${id}-days`">
        <span :id="`${id}-days`" class="field-error">{{ errors.days }}</span>
      </label>
      <p class="field-error" role="alert">{{ errors.server }}</p>
      <div class="dialog-actions">
        <button class="secondary" type="button" data-close :disabled="busy" @click="emit('update:open', false)">Cancel</button>
        <button :key="client ? 'save' : 'create'" ref="submit" class="primary" type="submit" :data-widest="client ? 'Saving...\nFailed' : 'Creating...\nFailed'">{{ client ? 'Save' : 'Create key' }}</button>
      </div>
    </form>
  </AppDialog>
</template>
