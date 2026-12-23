<script setup lang="ts">
import { reactive, ref, useId, watch } from 'vue'
import type { Connection } from '../api/api'
import AppDialog from '../ui/AppDialog.vue'
import Icon from '../ui/Icon.vue'
import PasswordField from '../ui/PasswordField.vue'
import ConfirmDialog from './ConfirmDialog.vue'
import { press } from '../ui/usePress'
import { errorText, useApi } from './util'

const props = defineProps<{ open: boolean; connection?: Connection }>()
const emit = defineEmits<{ 'update:open': [open: boolean]; saved: [] }>()

const api = useApi()
const id = useId()
const form = reactive({ url: '', key: '' })
const error = ref('')
const busy = ref(false)
const submit = ref<HTMLButtonElement>()
const removing = ref(false)
watch(() => props.open, () => {
  Object.assign(form, { url: props.connection?.url ?? '', key: '' })
  error.value = ''
})

async function save() {
  if (busy.value) return
  const url = form.url.trim(), key = form.key.trim()
  error.value = url ? '' : 'Enter the address.'
  if (error.value) return
  busy.value = true
  await press(submit.value!, async () => {
    try {
      await api.saveConnection(props.connection!.id, { url, ...(key ? { key } : {}) })
      emit('saved')
      emit('update:open', false)
    } catch (caught) {
      error.value = errorText(caught)
      throw caught
    }
  }, { lazy: true, loading: 'Saving', done: 'Saved' })
  busy.value = false
}

async function removeKey() {
  // Sends the saved address, so an unsaved edit of the field is not stored along the way.
  await api.saveConnection(props.connection!.id, { url: props.connection!.url, key: '' })
  emit('saved')
}
</script>

<template>
  <AppDialog :open="open" :labelledby="`${id}-title`" :dismissible="!busy" @update:open="emit('update:open', $event)">
    <form class="fields" novalidate @submit.prevent="save">
      <h2 :id="`${id}-title`">{{ connection?.label }} connection</h2>
      <label :for="`${id}-url`">Address</label>
      <input :id="`${id}-url`" v-model="form.url" type="url" autocomplete="off" spellcheck="false" :placeholder="connection?.default_url"
        :aria-invalid="!!error" :aria-describedby="`${id}-error`">
      <label :for="`${id}-key`">Key</label>
      <span class="row">
        <PasswordField :id="`${id}-key`" v-model="form.key" secret="key" autofocus autocomplete="new-password"
          :placeholder="connection?.has_key ? 'Saved. Type to replace it.' : 'Paste the key'" />
        <button v-if="connection?.has_key" class="icon-button error" type="button" :aria-label="`Remove the ${connection.label} key`"
          title="Remove key" @click="removing = true"><Icon name="trash" /></button>
      </span>
      <p :id="`${id}-error`" class="field-error" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button class="secondary" type="button" data-close :disabled="busy" @click="emit('update:open', false)">Cancel</button>
        <button ref="submit" class="primary" type="submit">Save</button>
      </div>
    </form>
  </AppDialog>
  <ConfirmDialog v-model:open="removing" title="Remove this key?" action="Remove key" :work="removeKey">
    FreeRouter forgets the saved {{ connection?.label }} key.
  </ConfirmDialog>
</template>

<style scoped>
.field-error { min-height: 1lh; }
.primary { min-width: 88px; }
</style>
