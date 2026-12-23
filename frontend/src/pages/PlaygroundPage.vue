<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useApi, usePoll } from '../dashboard/util'
import KindTest from '../media/KindTest.vue'
import ModelDialog from '../media/ModelDialog.vue'
import { stateOf } from '../media/state'
import Icon from '../ui/Icon.vue'
import '../dashboard/pages.css'

const route = useRoute()
const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getMedia(signal), 15_000)
const at = computed(() => Math.max(0, data.value?.kinds.findIndex((item) => item.id === route.params.kind) ?? 0))
const kind = computed(() => data.value?.kinds[at.value])
const choosing = ref(false)
</script>

<template>
  <div class="page dash playground">
    <h2 class="sr-only">Playground</h2>
    <p v-if="error" class="dash-notice" role="alert">
      {{ data ? 'Refresh failed, showing older data.' : '' }} {{ error }}
      <button v-if="!data" class="secondary" type="button" @click="restart()">Retry</button>
    </p>
    <div v-if="data || !error" class="split">
      <nav v-if="data" class="kinds" aria-label="Kinds" :style="{ '--at': at, '--n': data.kinds.length }">
        <RouterLink v-for="(item, index) in data.kinds" :key="item.id" :to="`/playground/${item.id}`" :aria-current="index === at ? 'page' : undefined" :title="`${item.label}: ${stateOf(item).text}`">
          <Icon :name="`m-${item.id}`" /><span>{{ item.label }}</span><i class="dot" :class="stateOf(item).dot" aria-hidden="true" />
        </RouterLink>
      </nav>
      <div v-else class="kinds ghost" />
      <!-- Kept alive, so each kind keeps its input and answer, and a running test goes on. -->
      <KeepAlive v-if="kind"><KindTest :key="kind.id" :kind="kind" @tested="restart()" @choose="choosing = true" /></KeepAlive>
      <div v-else class="ghost"><p class="sr-only" role="status">Loading kinds…</p></div>
    </div>
    <ModelDialog v-model:open="choosing" :kind="kind" @saved="restart()" />
  </div>
</template>

<style scoped>
.playground { display: flex; flex-direction: column; }
.split { flex: 1; display: grid; grid-template-columns: 200px minmax(0, 1fr); gap: 16px; min-height: 0; }
.kinds { position: relative; display: grid; grid-auto-rows: 40px; align-content: start; padding: 4px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); }
.kinds:not(.ghost)::before { content: ""; position: absolute; inset: 4px 4px auto; height: 40px; border-radius: var(--radius); background: var(--pressed-bg); transform: translateY(calc(var(--at) * 100%)); transition: transform .18s ease; }
.kinds a { position: relative; display: flex; align-items: center; gap: 10px; min-width: 0; padding: 0 12px; color: var(--muted); font-weight: 600; text-decoration: none; }
.kinds a:is(:hover, [aria-current]) { color: var(--text); }
.kinds a:focus-visible { outline-offset: -2px; }
.kinds span { flex: 1; }
.ghost { min-height: 52px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--hover); animation: freemodels-pulse 1.2s ease-in-out infinite; }
@media (min-width: 900px) { .playground { flex: 1 1 0; min-height: 460px; } }
@media (max-width: 899px) {
  .split { grid-template: auto 1fr / minmax(0, 1fr); }
  .kinds { grid-template: 44px / repeat(var(--n, 8), minmax(0, 1fr)); }
  .kinds:not(.ghost)::before { inset: 4px auto auto 4px; width: calc((100% - 8px) / var(--n)); height: 44px; transform: translateX(calc(var(--at) * 100%)); }
  .kinds a { justify-content: center; padding: 0; }
  .kinds span { position: absolute; width: 1px; height: 1px; clip-path: inset(50%); overflow: hidden; }
  .kinds .dot { position: absolute; inset: 6px 6px auto auto; width: 6px; height: 6px; }
}
</style>
