<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, useId } from 'vue'
import PasswordField from '../ui/PasswordField.vue'
import { press } from '../ui/usePress'
import { errorText, useApi } from './util'

const api = useApi()
const id = useId()
const email = ref('')
const password = ref('')
const error = ref('')
/** Unknown until loaded. */
const saved = ref<boolean>()
const button = ref<HTMLButtonElement>()
const aborter = new AbortController()

onMounted(async () => {
  try {
    saved.value = (await api.getFreeModelsAdmin(aborter.signal)).admin_login
  } catch {
    // Only the "saved" hint is lost; saving still works.
  }
})
onBeforeUnmount(() => aborter.abort())

async function save() {
  error.value = email.value.trim() && password.value ? '' : 'Enter the dashboard email and password.'
  if (error.value) return
  await press(button.value!, async () => {
    try {
      saved.value = (await api.putFreeModelsAdmin(email.value.trim(), password.value)).admin_login
      password.value = ''
    } catch (caught) {
      error.value = errorText(caught)
      throw caught
    }
  }, { lazy: true, loading: 'Saving', done: 'Saved' })
}
</script>

<template>
  <form class="connections-card" :aria-labelledby="`${id}-title`" novalidate @submit.prevent="save">
    <div class="connections-card-head">
      <h3 :id="`${id}-title`">FreeLLMAPI dashboard login</h3>
      <span class="muted small">{{ saved === undefined ? '' : saved ? 'Login saved' : 'No login saved' }}</span>
    </div>
    <div class="connections-field">
      <label class="connections-label" :for="`${id}-email`">Email</label>
      <input :id="`${id}-email`" v-model="email" type="email" autocomplete="off" :aria-invalid="!!error" :aria-describedby="`${id}-error`">
    </div>
    <div class="connections-field">
      <label class="connections-label" :for="`${id}-password`">Password</label>
      <PasswordField :id="`${id}-password`" v-model="password" autocomplete="new-password" :aria-invalid="!!error" :aria-describedby="`${id}-error`" />
      <span :id="`${id}-error`" class="field-error" role="alert">{{ error }}</span>
    </div>
    <div class="row"><button ref="button" class="secondary" type="submit">Save login</button></div>
  </form>
</template>

<style scoped>
.connections-card { gap: 12px; align-content: start; }
</style>
