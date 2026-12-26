<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref, useId, watch } from 'vue'
import AppDialog from '../ui/AppDialog.vue'
import Icon from '../ui/Icon.vue'
import PasswordField from '../ui/PasswordField.vue'
import { press } from '../ui/usePress'
import { errorText, useApi } from './util'

const api = useApi()
const id = useId()
const open = ref(false)
const form = reactive({ email: '', password: '' })
const error = ref('')
const busy = ref(false)
const submit = ref<HTMLButtonElement>()
/** Unknown until loaded. */
const saved = ref<boolean>()
const aborter = new AbortController()

onMounted(async () => {
  try {
    saved.value = (await api.getFreeModelsAdmin(aborter.signal)).admin_login
  } catch {
    // Only the "saved" hint is lost; saving still works.
  }
})
onBeforeUnmount(() => aborter.abort())
watch(open, () => {
  Object.assign(form, { email: '', password: '' })
  error.value = ''
})

async function save() {
  if (busy.value) return
  error.value = form.email.trim() && form.password ? '' : 'Enter the dashboard email and password.'
  if (error.value) return
  busy.value = true
  await press(submit.value!, async () => {
    try {
      saved.value = (await api.putFreeModelsAdmin(form.email.trim(), form.password)).admin_login
      open.value = false
    } catch (caught) {
      error.value = errorText(caught)
      throw caught
    }
  }, { lazy: true, loading: 'Saving', done: 'Saved' })
  busy.value = false
}
</script>

<template>
  <section class="login" :aria-labelledby="`${id}-heading`">
    <span class="mark" :data-saved="saved || undefined"><Icon name="keys" /></span>
    <div class="grow">
      <h3 :id="`${id}-heading`">FreeLLMAPI dashboard login</h3>
      <p class="small muted">Lets FreeRouter enable models that are turned off in FreeLLMAPI.</p>
    </div>
    <span class="small state" :class="saved ? 'positive' : 'muted'" role="status">{{ saved === undefined ? '' : saved ? 'Saved' : 'Not saved' }}</span>
    <button class="icon-button" type="button" aria-haspopup="dialog" aria-label="Edit the FreeLLMAPI dashboard login" title="Edit" @click="open = true"><Icon name="edit" /></button>

    <AppDialog v-model:open="open" :labelledby="`${id}-title`" :dismissible="!busy">
      <form class="fields" novalidate @submit.prevent="save">
        <h2 :id="`${id}-title`">FreeLLMAPI dashboard login</h2>
        <label :for="`${id}-email`">Email</label>
        <input :id="`${id}-email`" v-model="form.email" type="email" autofocus autocomplete="off" :aria-invalid="!!error" :aria-describedby="`${id}-error`">
        <label :for="`${id}-password`">Password</label>
        <PasswordField :id="`${id}-password`" v-model="form.password" autocomplete="new-password" :aria-invalid="!!error" :aria-describedby="`${id}-error`" />
        <p :id="`${id}-error`" class="field-error" role="alert">{{ error }}</p>
        <div class="dialog-actions">
          <button class="secondary" type="button" data-close :disabled="busy" @click="open = false">Cancel</button>
          <button ref="submit" class="primary" type="submit">Save login</button>
        </div>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
.login { display: flex; align-items: center; gap: 12px; min-width: 0; padding: var(--gutter); border-radius: var(--radius); background: var(--surface); }
.grow { min-width: 0; }
h3 { font-size: 15px; }
.mark { display: grid; place-items: center; width: 44px; height: 44px; flex: none; border-radius: var(--radius); background: var(--hover); color: var(--muted); }
.mark[data-saved] { background: color-mix(in srgb, var(--positive) 14%, transparent); color: var(--positive); }
/* Room for "Not saved" before the answer. */
.state { flex: none; min-width: 9ch; text-align: end; white-space: nowrap; }
.field-error { min-height: 1lh; }
.primary { min-width: 88px; }
@media (max-width: 767px) { .mark { display: none; } }
</style>
