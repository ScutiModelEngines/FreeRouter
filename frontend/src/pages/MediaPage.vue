<script setup lang="ts">
import { computed, ref } from 'vue'
import type { MediaKindId } from '../api/api'
import { useApi, usePoll } from '../dashboard/util'
import MediaCards from '../media/MediaCards.vue'
import ModelDialog from '../media/ModelDialog.vue'
import '../dashboard/pages.css'
import RetryButton from '../ui/RetryButton.vue'

const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getMedia(signal), 15_000)

const target = ref<MediaKindId>()
const kind = computed(() => data.value?.kinds.find((item) => item.id === target.value))
const choosing = ref(false)
function choose(id: MediaKindId) {
  target.value = id
  choosing.value = true
}
</script>

<template>
  <div class="page dash">
    <h2 class="sr-only">Media</h2>
    <p v-if="error" class="dash-notice" role="alert">
      {{ data ? 'Refresh failed, showing older data.' : '' }} {{ error }}
      <RetryButton v-if="!data" :retry="restart" />
    </p>
    <MediaCards v-if="data || !error" :kinds="data?.kinds" @choose="choose" />
    <p v-if="!data && !error" class="sr-only" role="status">Loading kinds…</p>
    <ModelDialog v-model:open="choosing" :kind="kind" @saved="restart()" />
  </div>
</template>
