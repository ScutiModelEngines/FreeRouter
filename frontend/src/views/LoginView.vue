<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, useId } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AuthFrame from '../dashboard/AuthFrame.vue'
import { errorText, useApi } from '../dashboard/util'
import PasswordField from '../ui/PasswordField.vue'
import '../dashboard/pages.css'

const api = useApi()
const route = useRoute()
const router = useRouter()
const id = useId()
const password = ref('')
const error = ref('')
const working = ref(false)
const field = ref<InstanceType<typeof PasswordField>>()
const aborter = new AbortController()

/** `next` only when it is a path inside this app. */
function target() {
  const next = route.query.next
  return typeof next === 'string' && next.startsWith('/') && !next.startsWith('//') && !next.includes('\\') ? next : '/dashboard'
}

onMounted(async () => {
  field.value?.focus()
  try {
    const auth = await api.getAuth(aborter.signal)
    if (auth.setup) await router.replace('/setup')
    else if (auth.signed_in) await router.replace(target())
  } catch (caught) {
    if (!aborter.signal.aborted) error.value = errorText(caught)
  }
})
onBeforeUnmount(() => aborter.abort())

async function submit() {
  if (working.value) return
  error.value = password.value ? '' : 'Enter the password.'
  if (error.value) return
  working.value = true
  try {
    await api.login(password.value)
    await router.replace(target())
  } catch (caught) {
    error.value = errorText(caught)
    working.value = false
    await nextTick()
    field.value?.focus()
  }
}
</script>

<template>
  <AuthFrame heading="Log in" :working="working" step="Logging you in…">
    <form class="auth-form" novalidate @submit.prevent="submit">
      <div class="auth-field">
        <label :for="`${id}-password`">Password</label>
        <PasswordField :id="`${id}-password`" ref="field" v-model="password" autocomplete="current-password" placeholder="Admin password"
          :aria-invalid="!!error" :aria-describedby="`${id}-error`" />
        <span :id="`${id}-error`" class="field-error" role="alert">{{ error }}</span>
      </div>
      <button class="primary" type="submit">Log in</button>
    </form>
  </AuthFrame>
</template>
