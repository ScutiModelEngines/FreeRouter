<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { errorText, useApi, usePoll } from '../dashboard/util'
import AppDialog from '../ui/AppDialog.vue'
import Icon from '../ui/Icon.vue'
import { press } from '../ui/usePress'
import { size } from './format'
import RetryButton from '../ui/RetryButton.vue'

const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getSessionSettings(signal))
const open = ref(false)
const limit = ref<number | ''>('')
const saveError = ref('')
const button = ref<HTMLButtonElement>()
watch(data, (next) => { if (next) limit.value = next.limit_gb })
const share = computed(() => data.value ? Math.min(100, data.value.used_bytes / (data.value.limit_gb * 1e7)) : 0)

function show() {
  open.value = true
  saveError.value = ''
  void restart()
}

async function save() {
  saveError.value = ''
  const value = limit.value
  if (value === '' || value < 1 || value > 1000) {
    saveError.value = 'Enter a number from 1 to 1000.'
    return
  }
  const result = await press(button.value!, async () => { await api.putSessionSettings(value); await restart() },
    { lazy: true, loading: 'Saving', done: 'Saved' })
  if (result && !result.ok) saveError.value = errorText(result.error)
}

function started(event: Event) {
  void press(event.currentTarget as HTMLElement, () => {}, { done: 'Started' })
}
</script>

<template>
  <button class="icon-button" :class="{ error: data?.dropped }" type="button" aria-haspopup="dialog" aria-label="Storage and downloads"
    :title="data?.dropped ? `Storage and downloads: ${data.dropped} records dropped` : 'Storage and downloads'" @click="show"><Icon name="gear" /></button>
  <AppDialog v-model:open="open" labelledby="records-title">
    <div class="row spread">
      <h2 id="records-title">Storage and downloads</h2>
      <button class="icon-button" type="button" aria-label="Close" title="Close" @click="open = false"><Icon name="close" /></button>
    </div>
    <div class="body">
      <p class="small muted">
        Records hold the full conversation text: prompts, code and tool output. Strings that look like keys or
        passwords are masked before saving. Masking is best effort, so a secret can stay in a record.
      </p>
      <div class="used">
        <p class="row spread small number" role="status">
          <template v-if="data"><span>{{ size(data.used_bytes) }} used</span><span class="muted">of {{ data.limit_gb }} GB</span></template>
          <span v-else-if="error" class="error">{{ error }} <RetryButton :retry="restart" /></span>
          <template v-else><span class="dash-value wide" /><span class="sr-only">Loading size…</span></template>
        </p>
        <div class="bar"><span :style="{ width: `${share}%` }" /></div>
        <p v-if="data?.dropped" class="small error">{{ data.dropped }} records dropped since the last start.</p>
      </div>
      <form novalidate @submit.prevent="save">
        <label class="connections-label" for="records-limit">Size limit (GB)</label>
        <div class="row">
          <input id="records-limit" v-model.number="limit" class="grow" type="number" min="1" max="1000" inputmode="numeric" autofocus :disabled="!data"
            :aria-invalid="!!saveError" aria-describedby="limit-error">
          <button ref="button" class="primary" type="submit" :disabled="!data">Save limit</button>
        </div>
        <p id="limit-error" class="field-error" role="alert">{{ saveError }}</p>
      </form>
      <div class="downloads">
        <a class="secondary" :href="api.sessionsExportUrl(false)" download @click="started">Download all</a>
        <a class="secondary" :href="api.sessionsExportUrl(true)" download @click="started">Download labelled</a>
      </div>
    </div>
  </AppDialog>
</template>

<style scoped>
h2 { margin: 0; }
.body { display: grid; gap: 18px; margin-block-start: 8px; }
.used, form { display: grid; gap: 6px; }
.bar { height: 6px; border-radius: var(--radius); background: var(--hover); overflow: hidden; }
.bar span { display: block; height: 100%; min-width: 4px; border-radius: var(--radius); background: var(--accent); }
input { min-width: 0; min-height: 32px; }
form .primary { min-width: 9em; }
.field-error { min-height: 1.55em; }
.downloads { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; padding-block-start: 16px; border-top: 1px solid var(--line); }
.downloads a { justify-content: center; }
</style>
