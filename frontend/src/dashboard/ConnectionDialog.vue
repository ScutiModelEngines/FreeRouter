<script setup lang="ts">
import { reactive, ref, useId, watch } from 'vue'
import type { Connection } from '../api/api'
import AppDialog from '../ui/AppDialog.vue'
import Icon from '../ui/Icon.vue'
import PasswordField from '../ui/PasswordField.vue'
import AccountList from './AccountList.vue'
import { press } from '../ui/usePress'
import { errorText, useApi } from './util'

const props = defineProps<{ open: boolean; connection?: Connection }>()
const emit = defineEmits<{ 'update:open': [open: boolean]; saved: [] }>()

const api = useApi()
const id = useId()
const form = reactive({ url: '', key: '', name: '' })
const error = ref('')
const busy = ref(false)
const submit = ref<HTMLButtonElement>()
const adder = ref<HTMLButtonElement>()
const keyField = ref<InstanceType<typeof PasswordField>>()
watch(() => props.open, () => {
  Object.assign(form, { url: props.connection?.url ?? '', key: '', name: '' })
  error.value = ''
})

async function save() {
  if (busy.value) return
  const url = form.url.trim()
  error.value = url ? '' : 'Enter the address.'
  if (error.value) return
  busy.value = true
  await press(submit.value!, async () => {
    try {
      await api.saveConnection(props.connection!.id, { url })
      if (form.key.trim()) await addKey()
      emit('saved')
      emit('update:open', false)
    } catch (caught) {
      error.value = errorText(caught)
      throw caught
    }
  }, { lazy: true, loading: 'Saving', done: 'Saved' })
  busy.value = false
}

async function addKey() {
  const name = form.name.trim()
  await api.addAccount(props.connection!.id, { key: form.key.trim(), ...(name ? { name } : {}) })
  Object.assign(form, { key: '', name: '' })
}

async function add() {
  if (busy.value) return
  error.value = form.key.trim() ? '' : 'Paste the key.'
  if (error.value) return keyField.value?.focus()
  busy.value = true
  await press(adder.value!, async () => {
    try {
      await addKey()
      emit('saved')
      keyField.value?.focus()
    } catch (caught) {
      error.value = errorText(caught)
      throw caught
    }
  }, { lazy: true, tip: 'Added' })
  busy.value = false
}
</script>

<template>
  <AppDialog :open="open" :labelledby="`${id}-title`" :dismissible="!busy" @update:open="emit('update:open', $event)">
    <form class="fields" novalidate @submit.prevent="save">
      <h2 :id="`${id}-title`">{{ connection?.label }} connection</h2>
      <label :for="`${id}-url`">Address</label>
      <input :id="`${id}-url`" v-model="form.url" type="url" autocomplete="off" spellcheck="false" :placeholder="connection?.default_url"
        :aria-invalid="!!error && !form.url.trim()" :aria-describedby="`${id}-error`">
      <h3>Accounts</h3>
      <AccountList :connection="connection" @changed="emit('saved')" />
      <label :for="`${id}-name`">Name of a new account</label>
      <input :id="`${id}-name`" v-model="form.name" maxlength="40" autocomplete="off" placeholder="Optional">
      <label :for="`${id}-key`">Its API key</label>
      <span class="row">
        <PasswordField :id="`${id}-key`" ref="keyField" v-model="form.key" secret="key" autofocus autocomplete="new-password"
          placeholder="Paste the key" :aria-describedby="`${id}-error`" @keydown.enter.prevent="add" />
        <button ref="adder" class="icon-button" type="button" aria-label="Add account" title="Add account" @click="add"><Icon name="plus" /></button>
      </span>
      <p :id="`${id}-error`" class="field-error" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button class="secondary" type="button" data-close :disabled="busy" @click="emit('update:open', false)">Cancel</button>
        <button ref="submit" class="primary" type="submit">Save</button>
      </div>
    </form>
  </AppDialog>
</template>

<style scoped>
h3 { margin-block-start: 8px; font-size: 15px; }
.field-error { min-height: 1lh; }
.primary { min-width: 88px; }
</style>
