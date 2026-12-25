<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { transportKey } from './api/api'
import { isProviderId, providerLabel } from './dashboard/util'
import NotificationBell from './notifications/NotificationBell.vue'
import ProblemToasts from './notifications/ProblemToasts.vue'
import { failed, signOut } from './router'
import AppShell from './shell/AppShell.vue'
import AppDialog from './ui/AppDialog.vue'
import ConnectError from './ui/ConnectError.vue'

const api = inject(transportKey)!
const route = useRoute()
const router = useRouter()
const signOutError = ref('')
const leaving = ref(false)

const crumb = computed(() => {
  if (route.name !== 'provider') return undefined
  const id = String(route.params.id)
  return isProviderId(id) ? providerLabel(id) : 'Not found'
})

async function leave() {
  if (leaving.value) return
  leaving.value = true
  signOutError.value = ''
  try {
    await signOut(api, router)
  } catch (error) {
    signOutError.value = error instanceof Error ? error.message : 'Something went wrong.'
  } finally {
    leaving.value = false
  }
}

async function retry() {
  const { path, query, hash } = router.resolve(failed.value!.to)
  await router.replace({ path, query, hash, force: true })
  return !failed.value
}
</script>

<template>
  <ConnectError v-if="failed" :message="failed.message" :retry="retry" />
  <!-- Nothing until the first navigation has settled. -->
  <template v-else-if="route.matched.length">
    <RouterView v-if="route.meta.bare" />
    <AppShell v-else :crumb="crumb" :leaving="leaving" @sign-out="leave">
      <template #tools><NotificationBell /></template>
      <RouterView />
    </AppShell>
    <ProblemToasts v-if="!route.meta.bare" />
  </template>
  <AppDialog :open="!!signOutError" title="Sign out failed" label="Sign out failed" @update:open="signOutError = ''">
    <p role="alert">{{ signOutError }}</p>
    <div class="dialog-actions">
      <button class="secondary" type="button" @click="signOutError = ''">Cancel</button>
      <button class="primary" type="button" autofocus @click="leave">Try again</button>
    </div>
  </AppDialog>
</template>
