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
import { useProblem } from '../notifications/problems'

const route = useRoute()
const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getMedia(signal), 15_000)
const { data: choices, error: choicesError, restart: reloadChoices } = usePoll((signal) => api.getFreeModelsChoices(signal))
useProblem(error, restart, () => !!data.value)
useProblem(choicesError, reloadChoices, () => !!choices.value)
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
    <p v-if="error && !data" class="muted">Not loaded.</p>
    <!-- Kept alive, so each kind keeps its input and answer, and a running test goes on. -->
    <KeepAlive>
      <ChatTest v-if="chatting || (data && !kind)" key="chat" :models="choices?.models" :failed="choicesError"><KindNav :kinds="tabs" current="chat" /></ChatTest>
      <KindTest v-else-if="kind" :key="kind.id" :kind="kind" @tested="restart()" @choose="choosing = true"><KindNav :kinds="tabs" :current="kind.id" /></KindTest>
    </KeepAlive>
    <div v-if="!chatting && !data && !error" class="play">
      <p class="sr-only" role="status">Loading kinds…</p>
      <div class="play-bar"><span class="ghost" /></div>
      <div class="play-view" />
      <div class="play-form"><div class="play-box ghost" /></div>
    </div>
    <ModelDialog v-model:open="choosing" :kind="kind" @saved="restart()" />
  </div>
</template>

<style scoped>
.playground { display: flex; flex-direction: column; flex: 1 1 0; min-height: 280px; }
.playground > .play { flex: 1; }
.ghost { min-width: 180px; min-height: 48px; border-radius: var(--radius); background: var(--hover); animation: freemodels-pulse 1.2s ease-in-out infinite; }
.play-bar .ghost { min-height: 36px; margin-inline-start: 10px; }
</style>
