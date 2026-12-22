<script setup lang="ts">
import { onBeforeUnmount, ref, useId, watch } from 'vue'
import type { Connection } from '../api/api'
import Icon from '../ui/Icon.vue'
import PasswordField from '../ui/PasswordField.vue'
import { press } from '../ui/usePress'
import ConfirmDialog from './ConfirmDialog.vue'
import { errorText, useApi } from './util'

const props = defineProps<{ connection: Connection }>()
const emit = defineEmits<{ changed: [] }>()

const api = useApi()
const id = useId()
const url = ref(props.connection.url)
// The server may tidy a saved address.
watch(() => props.connection.url, (value) => { url.value = value })
const key = ref('')
const urlError = ref('')
const result = ref({ text: '', ok: true })
const removing = ref(false)
const saveButton = ref<HTMLButtonElement>()
const testButton = ref<HTMLButtonElement>()
const aborter = new AbortController()
onBeforeUnmount(() => aborter.abort())

async function save() {
  urlError.value = url.value.trim() ? '' : 'Enter the address.'
  if (urlError.value) return
  result.value = { text: '', ok: true }
  await press(saveButton.value!, async () => {
    try {
      await api.saveConnection(props.connection.id, { url: url.value.trim(), ...(key.value.trim() ? { key: key.value.trim() } : {}) })
      key.value = ''
      emit('changed')
    } catch (error) {
      urlError.value = errorText(error)
      throw error
    }
  }, { lazy: true, loading: 'Saving', done: 'Saved' })
}

async function test() {
  result.value = { text: '', ok: true }
  await press(testButton.value!, async () => {
    try {
      const answer = await api.testConnection(props.connection.id, aborter.signal)
      result.value = { text: answer.message, ok: answer.ok }
      if (!answer.ok) throw new Error(answer.message)
    } catch (error) {
      if (!aborter.signal.aborted) result.value = { text: errorText(error), ok: false }
      throw error
    }
  }, { lazy: true, loading: 'Testing', done: 'Passed' })
}

async function removeKey() {
  // The saved address, so an unsaved edit of the field is not stored along the way.
  await api.saveConnection(props.connection.id, { url: props.connection.url, key: '' })
  emit('changed')
}
</script>

<template>
  <form class="connections-card" :aria-labelledby="`${id}-title`" novalidate @submit.prevent="save">
    <div class="connections-card-head">
      <h3 :id="`${id}-title`">{{ connection.label }}</h3>
      <span class="muted small">{{ connection.has_key ? 'Key saved' : connection.needs_key ? 'No key saved' : 'No key needed' }}</span>
    </div>
    <div class="connections-field">
      <label class="connections-label" :for="`${id}-url`">Address</label>
      <input :id="`${id}-url`" v-model="url" type="url" autocomplete="off" spellcheck="false" :placeholder="connection.default_url"
        :aria-invalid="!!urlError" :aria-describedby="`${id}-error`">
      <span :id="`${id}-error`" class="field-error" role="alert">{{ urlError }}</span>
    </div>
    <div class="connections-field">
      <label class="connections-label" :for="`${id}-key`">Key</label>
      <span class="row">
        <PasswordField :id="`${id}-key`" v-model="key" secret="key" autocomplete="new-password"
          :placeholder="connection.has_key ? 'Saved. Type to replace it.' : 'Paste the key'" />
        <button v-if="connection.has_key" class="icon-button error" type="button" :aria-label="`Remove the ${connection.label} key`"
          title="Remove key" @click="removing = true"><Icon name="trash" /></button>
      </span>
    </div>
    <div class="row wrap">
      <button ref="saveButton" class="secondary" type="submit">Save</button>
      <button ref="testButton" class="secondary" type="button" title="Tests the saved connection" @click="test">Test saved</button>
    </div>
    <p class="result" :class="result.ok ? 'positive' : 'error'" role="status">{{ result.text }}</p>

    <ConfirmDialog v-model:open="removing" title="Remove this key?" action="Remove key" :work="removeKey">
      FreeRouter forgets the saved {{ connection.label }} key.
    </ConfirmDialog>
  </form>
</template>

<style scoped>
.connections-card { gap: 12px; align-content: start; }
.row input { flex: 1; }
.result { min-height: 22px; overflow-wrap: anywhere; }
</style>
