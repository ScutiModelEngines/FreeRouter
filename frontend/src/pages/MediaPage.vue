<script setup lang="ts">
import { computed, ref } from 'vue'
import type { MediaKindId } from '../api/api'
import { useApi, usePoll } from '../dashboard/util'
import MediaRow from '../media/MediaRow.vue'
import ModelDialog from '../media/ModelDialog.vue'
import TestDialog from '../media/TestDialog.vue'
import '../dashboard/pages.css'

const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getMedia(signal), 15_000)
const ready = computed(() => data.value?.kinds.filter((kind) => kind.state === 'ready').length)

const target = ref<MediaKindId>()
const kind = computed(() => data.value?.kinds.find((item) => item.id === target.value))
const choosing = ref(false)
const testing = ref(false)
</script>

<template>
  <div class="page dash">
    <h2 class="sr-only">Media</h2>
    <section class="summary" aria-label="Summary">
      <p class="lead" role="status"><strong>{{ data ? `${ready} of ${data.kinds.length}` : '–' }}</strong> <span class="muted">kinds ready</span></p>
      <p class="small muted grow">Everything that is not chat, on the same address and client keys. These requests are counted in Analysis; their content is not saved.</p>
    </section>
    <p v-if="error" class="dash-notice" role="alert">
      {{ data ? 'Refresh failed, showing older data.' : '' }} {{ error }}
      <button v-if="!data" class="secondary" type="button" @click="restart()">Retry</button>
    </p>
    <div class="kinds">
      <ul v-if="data" aria-label="Kinds">
        <MediaRow v-for="item in data.kinds" :key="item.id" :kind="item" @choose="target = item.id; choosing = true" @test="target = item.id; testing = true" />
      </ul>
      <template v-else-if="!error">
        <div v-for="n in 8" :key="n" class="ghost" />
        <p class="sr-only" role="status">Loading kinds…</p>
      </template>
    </div>
    <ModelDialog v-model:open="choosing" :kind="kind" @saved="restart()" />
    <TestDialog v-model:open="testing" :kind="kind" @tested="restart()" />
  </div>
</template>

<style scoped>
.summary { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 24px; padding: 16px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); }
.summary p { margin: 0; }
.summary .grow { flex: 1 1 260px; }
.lead strong { margin-inline-end: 4px; font-size: 28px; line-height: 1.2; font-variant-numeric: tabular-nums; }
.kinds { container-type: inline-size; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); overflow: clip; }
.kinds ul { margin: 0; padding: 0; list-style: none; }
.ghost { height: 68px; border-top: 1px solid var(--line); animation: freemodels-pulse 1.2s ease-in-out infinite; background: var(--hover); }
</style>
