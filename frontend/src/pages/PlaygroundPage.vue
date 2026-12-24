<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useApi, usePoll } from '../dashboard/util'
import ChatTest from '../media/ChatTest.vue'
import KindNav from '../media/KindNav.vue'
import KindTest from '../media/KindTest.vue'
import ModelDialog from '../media/ModelDialog.vue'
import { stateOf } from '../media/state'
import '../dashboard/pages.css'
import RetryButton from '../ui/RetryButton.vue'

const route = useRoute()
const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getMedia(signal), 15_000)
const { data: choices, error: choicesError, restart: reloadChoices } = usePoll((signal) => api.getFreeModelsChoices(signal))
const chatting = computed(() => !route.params.kind || route.params.kind === 'chat')
const kind = computed(() => data.value?.kinds.find((item) => item.id === route.params.kind))
const tabs = computed(() => [
  { id: 'chat', label: 'Chat', ...(choices.value?.models.some((model) => model.available) ? { text: 'Ready', dot: 'ok' } : { text: choices.value ? 'No route is ready' : 'Not loaded yet', dot: '' }) },
  ...(data.value?.kinds ?? []).map((item) => ({ id: item.id, label: item.label, ...stateOf(item) })),
])
const choosing = ref(false)
</script>

<template>
  <div class="page dash playground">
    <h2 class="sr-only">Playground</h2>
    <p v-if="error" class="dash-notice" role="alert">
      {{ data ? 'Refresh failed, showing older data.' : '' }} {{ error }}
      <RetryButton v-if="!data" :retry="restart" />
    </p>
    <div class="split">
      <KindNav v-if="data || error" :kinds="tabs" :current="String(route.params.kind || 'chat')" />
      <div v-else class="ghost" />
      <!-- Kept alive, so each kind keeps its input and answer, and a running test goes on. -->
      <KeepAlive>
        <ChatTest v-if="chatting || (data && !kind)" key="chat" :models="choices?.models" :failed="choicesError" @retry="reloadChoices()" />
        <KindTest v-else-if="kind" :key="kind.id" :kind="kind" @tested="restart()" @choose="choosing = true" />
      </KeepAlive>
      <div v-if="!chatting && !data && !error" class="ghost"><p class="sr-only" role="status">Loading kinds…</p></div>
    </div>
    <ModelDialog v-model:open="choosing" :kind="kind" @saved="restart()" />
  </div>
</template>

<style scoped>
.playground { display: flex; flex-direction: column; }
.split { flex: 1; display: grid; grid-template-columns: 200px minmax(0, 1fr); gap: var(--gap); min-height: 0; }
.ghost { min-height: 64px; border-radius: var(--radius); background: var(--hover); animation: freemodels-pulse 1.2s ease-in-out infinite; }
.playground:has(.chat) { flex: 1 1 0; min-height: 460px; }
@media (min-width: 900px) { .playground { flex: 1 1 0; min-height: 460px; } }
@media (max-width: 899px) {
  .split { grid-template: auto 1fr / minmax(0, 1fr); }
}
</style>
