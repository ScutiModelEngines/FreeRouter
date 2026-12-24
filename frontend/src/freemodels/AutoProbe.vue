<script setup lang="ts">
import { ref, watch } from 'vue'
import { errorText, millis, providerLabel, useApi, usePoll, when } from '../dashboard/util'
import { press } from '../ui/usePress'
import '../dashboard/pages.css'
import RetryButton from '../ui/RetryButton.vue'

const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getAutoProbe(signal), 30_000)
const enabled = ref(false)
const budget = ref<number | ''>('')
const dirty = ref(false)
const saveError = ref('')
const button = ref<HTMLButtonElement>()
// A poll never overwrites an edit that is not saved yet.
watch(data, (next) => {
  if (!next || dirty.value) return
  enabled.value = next.enabled
  budget.value = next.daily_requests
})

async function save() {
  saveError.value = ''
  const value = budget.value
  if (value === '' || !Number.isInteger(value) || value < 0 || value > 1000) {
    saveError.value = 'Enter a whole number from 0 to 1000.'
    return
  }
  const result = await press(button.value!, async () => {
    await api.putAutoProbe(enabled.value, value)
    dirty.value = false
    await restart()
  }, { lazy: true, loading: 'Saving', done: 'Saved' })
  if (result && !result.ok) saveError.value = errorText(result.error)
}
</script>

<template>
  <section class="bench-panel" aria-labelledby="autoprobe-title">
    <header class="bench-head">
      <div>
        <h3 id="autoprobe-title">Automatic probes</h3>
        <p class="small muted">
          Every 15 minutes FreeRouter tests one verified-free route that failed or was not tested lately, so it can come
          back to Smart routing. One probe uses up to 2 requests.
        </p>
      </div>
      <p class="small muted number" role="status">
        <template v-if="data">{{ data.used_today }} of {{ data.daily_requests }} requests used today (UTC)</template>
        <template v-else-if="!error"><span class="spinner inline" /> Loading…</template>
      </p>
    </header>
    <p v-if="error" class="small error" role="alert">{{ error }} <RetryButton :retry="restart" /></p>
    <form class="bench-checks" novalidate @submit.prevent="save" @input="dirty = true">
      <label class="bench-check"><input v-model="enabled" type="checkbox" role="switch" :disabled="!data"> Run automatic probes</label>
      <label class="row">Daily request budget
        <input v-model.number="budget" class="budget" type="number" min="0" max="1000" inputmode="numeric" :disabled="!data"
          :aria-invalid="!!saveError" aria-describedby="budget-error">
      </label>
      <button ref="button" class="secondary" type="submit" :disabled="!data">Save</button>
    </form>
    <p id="budget-error" class="field-error" role="alert" :hidden="!saveError">{{ saveError }}</p>
    <template v-if="data">
      <p v-if="!data.results.length" class="small muted">No probe results since the last start.</p>
      <div v-else class="table-wrap bench-table small" role="region" aria-label="Last probe results" tabindex="0">
        <table>
          <thead><tr><th scope="col">Time</th><th scope="col">Provider</th><th scope="col">Model</th><th scope="col">Result</th><th scope="col">First token</th><th scope="col">Total</th></tr></thead>
          <tbody>
            <tr v-for="row in data.results" :key="`${row.at}-${row.router}-${row.model_id}`">
              <td>{{ when(row.at) }}</td>
              <td>{{ providerLabel(row.router) }}</td>
              <td>{{ row.model_id }}</td>
              <td class="bench-note" :class="row.passed ? 'positive' : 'error'">{{ row.passed ? 'Passed' : row.error || 'Failed' }}</td>
              <td>{{ millis(row.first_ms) }}</td>
              <td>{{ millis(row.total_ms) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </section>
</template>

<style scoped>
.budget { width: 96px; }
.spinner.inline { display: inline-block; vertical-align: -2px; }
</style>
