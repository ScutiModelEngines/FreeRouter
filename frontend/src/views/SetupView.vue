<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, reactive, ref, useId, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../api/api'
import AuthFrame from '../dashboard/AuthFrame.vue'
import { errorText, useApi } from '../dashboard/util'
import PasswordField from '../ui/PasswordField.vue'
import '../dashboard/pages.css'

const api = useApi()
const router = useRouter()
const id = useId()
const form = reactive({ code: '', password: '', repeat: '' })
const errors = reactive({ code: '', password: '', repeat: '' })
const working = ref(false)
const codeField = ref<HTMLInputElement>()
const passwordField = ref<InstanceType<typeof PasswordField>>()
const shown = ref(false)
const aborter = new AbortController()

onMounted(async () => {
  codeField.value?.focus()
  try {
    if (!(await api.getAuth(aborter.signal)).setup) await router.replace('/login')
  } catch (caught) {
    if (!aborter.signal.aborted) errors.code = errorText(caught)
  }
})
onBeforeUnmount(() => aborter.abort())

// Showing the password from the repeat field removes that field and the focus with it.
watch(shown, async () => {
  await nextTick()
  if (document.activeElement === document.body) passwordField.value?.focus()
})

async function submit() {
  if (working.value) return
  errors.code = form.code.trim() ? '' : 'Enter the setup code.'
  errors.password = form.password ? '' : 'Choose a password.'
  errors.repeat = shown.value || form.repeat === form.password ? '' : 'The passwords do not match.'
  if (errors.code || errors.password || errors.repeat) return
  working.value = true
  try {
    await api.setup(form.code.trim(), form.password)
    await router.replace('/dashboard')
  } catch (caught) {
    // A wrong code is 401 and too many tries 429; anything else is about the password.
    const aboutCode = caught instanceof ApiError && (caught.status === 401 || caught.status === 429)
    errors[aboutCode ? 'code' : 'password'] = errorText(caught)
    working.value = false
    await nextTick()
    const field = aboutCode ? codeField : passwordField
    field.value?.focus()
  }
}
</script>

<template>
  <AuthFrame heading="First run" :working="working" step="Setting up FreeRouter…">
    <form class="auth-form" novalidate @submit.prevent="submit">
      <label>Setup code
        <input ref="codeField" v-model="form.code" autocomplete="one-time-code" spellcheck="false" placeholder="From the service logs"
          :aria-invalid="!!errors.code" :aria-describedby="`${id}-code`">
        <span :id="`${id}-code`" class="field-error" role="alert">{{ errors.code }}</span>
      </label>
      <div class="auth-field">
        <label :for="`${id}-new`">New password</label>
        <PasswordField :id="`${id}-new`" ref="passwordField" v-model="form.password" v-model:shown="shown" autocomplete="new-password" placeholder="Admin password"
          :aria-invalid="!!errors.password" :aria-describedby="`${id}-password`" />
        <span :id="`${id}-password`" class="field-error" role="alert">{{ errors.password }}</span>
      </div>
      <!-- A visible password needs no repeat. -->
      <div v-if="!shown" class="auth-field">
        <label :for="`${id}-again`">Repeat password</label>
        <PasswordField :id="`${id}-again`" v-model="form.repeat" v-model:shown="shown" autocomplete="new-password" placeholder="The same password again"
          :aria-invalid="!!errors.repeat" :aria-describedby="`${id}-repeat`" />
        <span :id="`${id}-repeat`" class="field-error" role="alert">{{ errors.repeat }}</span>
      </div>
      <button class="primary" type="submit">Set password</button>
    </form>
  </AuthFrame>
</template>
