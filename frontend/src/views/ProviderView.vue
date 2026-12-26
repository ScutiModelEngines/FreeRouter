<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { health, isProviderId, providerLabel, useApi, usePoll } from '../dashboard/util'
import { useProblem } from '../notifications/problems'
import PhoneHead from '../shell/PhoneHead.vue'
import Icon from '../ui/Icon.vue'
import { press } from '../ui/usePress'
import NotFoundView from './NotFoundView.vue'
import '../dashboard/pages.css'

const api = useApi()
const route = useRoute()
const id = computed(() => String(route.params.id ?? ''))
const known = computed(() => isProviderId(id.value))
// Not polled: a passing health failure must not throw away an open frame.
const { data: overview, error, restart } = usePoll((signal) => api.getOverview(signal))
useProblem(error, restart, () => !!overview.value)
watch(id, () => { if (known.value) void restart() })

const provider = computed(() => overview.value?.providers.find((item) => item.id === id.value))
const framed = window.self !== window.top
const address = computed(() => {
  const item = provider.value
  if (item?.dashboard === 'proxy') return new URL('admin', document.baseURI).href
  if (item?.dashboard === 'frame') return `${location.protocol}//${location.hostname}:${item.port}/`
  return ''
})
const showFrame = computed(() => !!address.value && !(framed && provider.value?.dashboard === 'proxy'))

const retryButton = ref<HTMLButtonElement>()
const retry = () => press(retryButton.value!, async () => {
  await restart()
  if (error.value) throw new Error(error.value)
}, { lazy: true, loading: 'Checking', done: 'Checked' })
</script>

<template>
  <NotFoundView v-if="!known" />
  <div v-else class="page-fill">
    <PhoneHead :title="providerLabel(id)" back="/dashboard" />
    <div class="dash-head bar">
      <h2 class="row">
        <span class="sr-only">{{ providerLabel(id) }}</span>
        <span v-if="provider" class="row muted small"><span class="dot" :class="health(provider.healthy).dot" aria-hidden="true" />{{ health(provider.healthy).text }}</span>
      </h2>
      <a v-if="address" class="secondary" :href="address" target="_blank" rel="noopener noreferrer"><Icon name="external" />Open in new tab</a>
    </div>

    <template v-if="!provider && !error">
      <p class="hint muted small" role="status">Loading…</p>
      <div class="frame-blank" />
    </template>
    <div v-else-if="!provider || provider.healthy === false" class="state">
      <p role="alert">{{ provider ? `${provider.label} is not answering.` : 'No data for this provider.' }}</p>
      <div><button ref="retryButton" class="secondary" type="button" @click="retry">Retry</button></div>
    </div>
    <template v-else-if="showFrame">
      <p class="hint muted small">If the page stays empty, the provider refused to be framed here; use “Open in new tab”.</p>
      <iframe :key="id" :src="address" :title="`${provider.label} dashboard`" />
    </template>
    <p v-else class="state muted">{{ address ? 'This page cannot be shown inside another frame. Use “Open in new tab”.' : 'This provider has no page to show.' }}</p>
  </div>
</template>

<style scoped>
.bar { min-height: 48px; padding: 8px 16px; }
.state { display: grid; gap: 12px; padding: 16px; }
.hint { padding: 0 16px 8px; }
iframe { flex: 1; width: 100%; min-height: 0; border: 0; border-top: 1px solid var(--line); background: #fff; }
.frame-blank { flex: 1; background: var(--hover); animation: freemodels-pulse 1.2s ease-in-out infinite; }
@media (max-width: 767px) { .bar { min-height: 60px; } }
</style>
