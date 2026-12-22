<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { transportKey } from './api/api'
import { isProviderId, providerLabel } from './dashboard/util'
import { failed, signOut } from './router'
import AppShell from './shell/AppShell.vue'
import AppDialog from './ui/AppDialog.vue'

const api = inject(transportKey)!
const route = useRoute()
const router = useRouter()
const signOutError = ref('')

const crumb = computed(() => {
  if (route.name !== 'provider') return undefined
  const id = String(route.params.id)
  return isProviderId(id) ? providerLabel(id) : 'Not found'
})

async function leave() {
  signOutError.value = ''
  try {
    await signOut(api, router)
  } catch (error) {
    signOutError.value = error instanceof Error ? error.message : 'Something went wrong.'
  }
}

function retry() {
  const { path, query, hash } = router.resolve(failed.value!.to)
  failed.value = null
  void router.replace({ path, query, hash, force: true })
}
</script>

<template>
  <main v-if="failed" class="unreachable">
    <div>
      <p role="alert">{{ failed.message }}</p>
      <button class="primary" type="button" @click="retry">Retry</button>
    </div>
  </main>
  <!-- Nothing until the first navigation has settled. -->
  <template v-else-if="route.matched.length">
    <RouterView v-if="route.meta.bare" />
    <AppShell v-else :crumb="crumb" @sign-out="leave">
      <RouterView />
    </AppShell>
  </template>
  <AppDialog :open="!!signOutError" title="Sign out failed" label="Sign out failed" @update:open="signOutError = ''">
    <p role="alert">{{ signOutError }}</p>
    <div class="dialog-actions">
      <button class="secondary" type="button" @click="signOutError = ''">Cancel</button>
      <button class="primary" type="button" autofocus @click="leave">Try again</button>
    </div>
  </AppDialog>
</template>

<style scoped>
.unreachable { display: grid; place-content: center; height: var(--view-height); padding: 16px; }
.unreachable > div { display: grid; justify-items: center; gap: 16px; max-width: 400px; padding: 32px; text-align: center; border-radius: var(--radius); background: var(--panel); }
</style>
