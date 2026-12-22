<script setup lang="ts">
import { reactive, ref, useId } from 'vue'
import type { FreeModels } from '../api/api'
import RouteSelect from './RouteSelect.vue'
import type { SelectedRoute } from './constants'

defineProps<{
  data: FreeModels | null
  selected: Map<string, SelectedRoute>
  off: Set<string>
  reload: (includeDisabled?: boolean) => Promise<void>
}>()
const emit = defineEmits<{ changed: [message: string] }>()

const id = useId()
const pricing = reactive({ assume: false, smart: false })
const invalid = ref('')
const cap = ref<HTMLInputElement>()
const timeout = ref<HTMLInputElement>()
const parallel = ref<HTMLInputElement>()

function onLimit() {
  invalid.value = ''
  emit('changed', 'Settings changed. Preview again before starting.')
}

function onPricing() {
  if (!pricing.assume) pricing.smart = false
  emit('changed', 'Pricing options changed. Preview again.')
}

/** The checked limits, or the message of the first bad field, which is focused. */
function read(): { error: string } | { cap: number | null; timeout: number; parallel: number; assume: boolean; smart: boolean } {
  const fields = [
    { key: 'cap', input: cap.value!, min: 2, max: 200, label: 'Request cap', optional: true },
    { key: 'timeout', input: timeout.value!, min: 1, max: 600, label: 'Timeout', optional: false },
    { key: 'parallel', input: parallel.value!, min: 1, max: 16, label: 'Parallel routes', optional: false },
  ]
  const values: (number | null)[] = []
  for (const { key, input, min, max, label, optional } of fields) {
    const text = input.value.trim()
    if (optional && !text && !input.validity.badInput) {
      values.push(null)
      continue
    }
    const value = Number(text)
    if (!/^\d+$/.test(text) || value < min || value > max) {
      invalid.value = key
      input.focus()
      return { error: `${label} must be a whole number from ${min} to ${max}.` }
    }
    values.push(value)
  }
  invalid.value = ''
  return { cap: values[0], timeout: values[1]!, parallel: values[2]!, assume: pricing.assume, smart: pricing.smart }
}

defineExpose({ read })
</script>

<template>
  <div class="freemodels-benchmark-column">
    <section class="freemodels-benchmark-card">
      <h3>Run configuration</h3>
      <p class="freemodels-benchmark-description">Choose the request budget and execution limits.</p>
      <div class="connections-fields">
        <div class="connections-field">
          <label class="connections-label" :for="`${id}-cap`">Request cap (optional)</label>
          <input :id="`${id}-cap`" ref="cap" type="number" name="max_requests" min="2" max="200" step="1" inputmode="numeric"
            placeholder="All eligible routes" autocomplete="off" :aria-describedby="`${id}-cap-hint`" :aria-invalid="invalid === 'cap' || undefined" @input="onLimit" />
          <span :id="`${id}-cap-hint`" class="connections-hint small muted">Leave blank to test all eligible routes, or enter 2 to 200.</span>
        </div>
        <div class="connections-field">
          <label class="connections-label" :for="`${id}-timeout`">Timeout (seconds)</label>
          <input :id="`${id}-timeout`" ref="timeout" type="number" name="timeout_seconds" min="1" max="600" step="1" inputmode="numeric"
            value="60" autocomplete="off" :aria-describedby="`${id}-timeout-hint`" :aria-invalid="invalid === 'timeout' || undefined" @input="onLimit" />
          <span :id="`${id}-timeout-hint`" class="connections-hint small muted">Per request. 1 to 600.</span>
        </div>
        <div class="connections-field">
          <label class="connections-label" :for="`${id}-parallel`">Parallel routes</label>
          <input :id="`${id}-parallel`" ref="parallel" type="number" name="parallel" min="1" max="16" step="1" inputmode="numeric"
            value="4" autocomplete="off" :aria-describedby="`${id}-parallel-hint`" :aria-invalid="invalid === 'parallel' || undefined" @input="onLimit" />
          <span :id="`${id}-parallel-hint`" class="connections-hint small muted">Routes tested at once. 1 to 16. A provider with one account still runs one at a time.</span>
        </div>
      </div>
    </section>
    <section class="freemodels-benchmark-card">
      <h3>Route selection</h3>
      <p class="freemodels-benchmark-description">All eligible providers are included by default.</p>
      <details class="freemodels-disclosure">
        <summary>Choose providers or routes (optional)</summary>
        <RouteSelect :data="data" :selected="selected" :off="off" :reload="reload" @changed="emit('changed', '')" />
      </details>
    </section>
    <section class="freemodels-benchmark-card">
      <h3>Pricing safety</h3>
      <p class="freemodels-benchmark-description">Verified-free routes are the default.</p>
      <div class="freemodels-pricing" role="group" aria-label="Pricing options">
        <label class="freemodels-route">
          <input v-model="pricing.assume" type="checkbox" @change="onPricing" />
          <span class="freemodels-route-text">Benchmark assumed-free routes — may incur charges</span>
        </label>
        <label class="freemodels-route">
          <input v-model="pricing.smart" type="checkbox" :disabled="!pricing.assume" @change="onPricing" />
          <span class="freemodels-route-text">Allow passing assumed-free routes in Smart — may incur charges</span>
        </label>
      </div>
    </section>
  </div>
</template>
