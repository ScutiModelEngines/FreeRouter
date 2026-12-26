<script setup lang="ts">
import { ref, watch } from 'vue'
import { errorText, millis, providerLabel, useApi, usePoll, when } from '../dashboard/util'
import { press } from '../ui/usePress'
import '../dashboard/pages.css'
import DataTable from '../ui/DataTable.vue'
import { remembered } from '../ui/remembered'
import type { Column } from '../ui/columns'
import type { AutoProbeStatus } from '../api/types'
import { useProblem } from '../notifications/problems'

type Row = AutoProbeStatus['results'][number]
const outcome = (row: Row) => row.passed ? 'Passed' : row.error || 'Failed'
const COLUMNS: Column<Row>[] = [
  { id: 'model', label: 'Model', width: 145, text: (row) => row.model_id },
  { id: 'result', label: 'Result', width: 150, grow: true, text: outcome },
  { id: 'at', label: 'Time', width: 184, text: (row) => when(row.at) },
  { id: 'first', label: 'First token', width: 100, text: (row) => millis(row.first_ms) },
  { id: 'total', label: 'Total', width: 100, text: (row) => millis(row.total_ms) },
]

const api = useApi()
const { data, error, restart } = usePoll((signal) => api.getAutoProbe(signal), 30_000)
useProblem(error, restart, () => !!data.value)
const last = remembered('probes', 5, () => data.value?.results.length)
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
          Every 15 minutes FreeRouter tests one free route that failed or was not tested lately, so it can come back to
          Smart routing. A route that is free only by your word is tested once a day, and only while it fails. One probe
          uses up to 3 requests.
        </p>
      </div>
      <p class="small muted number" role="status">
        <template v-if="data">{{ data.used_today }} of {{ data.daily_requests }} requests used today (UTC)</template>
        <template v-else-if="!error"><span class="spinner inline" /> Loading…</template>
      </p>
    </header>
    <form class="bench-checks" novalidate @submit.prevent="save" @input="dirty = true">
      <label class="bench-check"><input v-model="enabled" type="checkbox" role="switch" :disabled="!data"> Run automatic probes</label>
      <label class="row">Daily request budget
        <input v-model.number="budget" class="budget" type="number" min="0" max="1000" inputmode="numeric" :disabled="!data"
          :aria-invalid="!!saveError" aria-describedby="budget-error">
      </label>
      <button ref="button" class="secondary" type="submit" :disabled="!data">Save</button>
    </form>
    <p id="budget-error" class="field-error" role="alert" :hidden="!saveError">{{ saveError }}</p>
    <template v-if="data || !error">
      <p v-if="!(data ? data.results.length : last)" class="small muted">{{ data ? 'No probe results since the last start.' : 'Loading…' }}</p>
      <DataTable v-else class="bench-table small" label="Last probe results" :columns="COLUMNS" :rows="data?.results"
        :row-key="(row) => `${row.at}-${row.router}-${row.model_id}`" :note="(row) => providerLabel(row.router)">
        <template #result="{ row }"><span :class="row.passed ? 'positive' : 'error'">{{ outcome(row) }}</span></template>
      </DataTable>
    </template>
  </section>
</template>

<style scoped>
.budget { width: 96px; }
.spinner.inline { display: inline-block; vertical-align: -2px; }
</style>
