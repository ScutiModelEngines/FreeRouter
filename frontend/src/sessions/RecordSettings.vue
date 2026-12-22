<script setup lang="ts">
import { ref, watch } from 'vue'
import { errorText, useApi, usePoll } from '../dashboard/util'
import { press } from '../ui/usePress'
import { size } from './format'

const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getSessionSettings(signal))
const limit = ref<number | ''>('')
const saveError = ref('')
const button = ref<HTMLButtonElement>()
watch(data, (next) => { if (next) limit.value = next.limit_gb })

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
  <section class="records" aria-label="Records">
    <p class="small">
      Records hold the full conversation text: prompts, code and tool output. Strings that look like keys or
      passwords are masked before saving. Masking is best effort, so a secret can stay in a record.
    </p>
    <p v-if="error" class="dash-notice" role="alert">{{ error }} <button class="secondary" type="button" @click="restart()">Retry</button></p>
    <div class="row wrap">
      <form class="row wrap" novalidate @submit.prevent="save">
        <label class="row">Size limit (GB)
          <input v-model.number="limit" type="number" min="1" max="1000" inputmode="numeric" :disabled="!data"
            :aria-invalid="!!saveError" aria-describedby="limit-error">
        </label>
        <button ref="button" class="secondary" type="submit" :disabled="!data">Save limit</button>
      </form>
      <p class="small muted number" role="status">
        <template v-if="data">{{ size(data.used_bytes) }} used<template v-if="data.dropped"> · {{ data.dropped }} records dropped since the last start</template></template>
        <template v-else-if="!error"><span class="spinner inline" /> Loading size…</template>
      </p>
      <span class="grow" />
      <a class="secondary" :href="api.sessionsExportUrl(false)" download @click="started">Download all</a>
      <a class="secondary" :href="api.sessionsExportUrl(true)" download @click="started">Download labelled</a>
    </div>
    <p id="limit-error" class="field-error" role="alert">{{ saveError }}</p>
  </section>
</template>

<style scoped>
.records { display: grid; gap: 8px; min-width: 0; padding: 14px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); }
input { width: 96px; }
.spinner.inline { display: inline-block; vertical-align: -2px; }
a.secondary { justify-content: center; min-width: 11em; }
</style>
