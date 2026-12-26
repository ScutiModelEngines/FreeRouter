<script setup lang="ts">
import { computed, ref } from 'vue'
import type { ProviderUpdate } from '../api/api'
import Icon from '../ui/Icon.vue'
import { press } from '../ui/usePress'
import { errorText, useApi } from './util'

/** `ready`: the updater is set up on the server. */
const props = defineProps<{ label: string; ready?: boolean; update?: ProviderUpdate; restart: () => Promise<boolean> }>()

const api = useApi()
const button = ref<HTMLButtonElement>()
const error = ref('')
/** What the switch shows until the server has answered. */
const wanted = ref<boolean>()
const busy = computed(() => !!props.update && props.update.state !== 'idle')

const text = computed(() => {
  const { update, ready } = props
  if (error.value) return error.value
  if (!update) return ''
  if (!ready) return 'Updates are not set up on the server'
  if (update.state === 'waiting') return 'Waiting for the update'
  if (update.state === 'updating') return `Updating to ${update.latest}`
  if (update.failed) return `${update.latest}: ${update.note}`
  if (update.newer) return update.note || `${update.latest} is available`
  return update.latest ? 'Up to date' : 'No release list'
})

const install = () => press(button.value!, async () => {
  await api.installUpdate(props.update!.id)
  await props.restart()
}, { lazy: true, tip: 'Update started' })

async function setAuto(event: Event) {
  if (wanted.value !== undefined) return
  error.value = ''
  wanted.value = (event.target as HTMLInputElement).checked
  try {
    await api.setAutoUpdate(props.update!.id, wanted.value)
    await props.restart()
  } catch (caught) {
    error.value = errorText(caught)
  }
  wanted.value = undefined
}
</script>

<template>
  <div class="update">
    <div class="what">
      <strong>{{ update?.current ? `Version ${update.current}` : update ? 'Version unknown' : 'Version' }}</strong>
      <span class="small" :class="{ error: error || update?.failed, new: update?.newer && !update.failed && !busy }" :title="text" role="status">{{ text }}</span>
    </div>
    <span v-if="busy" class="working"><span class="spinner" /></span>
    <button v-else-if="ready && update?.newer" ref="button" class="icon-button" type="button" :aria-label="`Update ${label} to ${update.latest}`" title="Update now" @click="install"><Icon name="download" /></button>
    <label class="bench-check" title="Installs new versions every night"><input type="checkbox" role="switch" :aria-label="`Update ${label} by itself`" :checked="wanted ?? update?.auto ?? false" :disabled="!ready || !update" @change="setAuto"> Auto</label>
  </div>
</template>

<style scoped>
.update { display: flex; align-items: center; gap: 8px; min-width: 0; min-height: 44px; padding-block-start: 12px; border-top: 1px solid var(--line); }
.what { display: grid; flex: 1; min-width: 0; font-variant-numeric: tabular-nums; }
.what span { display: -webkit-box; min-height: 1lh; overflow: hidden; color: var(--muted); overflow-wrap: anywhere; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
.what span.new { color: var(--accent); }
.what span.error { color: var(--error); }
.working { display: grid; place-items: center; width: 32px; height: 32px; flex: none; }
.bench-check { flex: none; }
</style>
