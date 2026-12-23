<script setup lang="ts">
import { reactive, ref, useId } from 'vue'

const emit = defineEmits<{ changed: [message: string] }>()

const id = useId()
const pricing = reactive({ assume: false, smart: false })
const disabled = ref(false)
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
function read(): { error: string } | { cap: number | null; timeout: number; parallel: number; assume: boolean; smart: boolean; disabled: boolean } {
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
  return { cap: values[0], timeout: values[1]!, parallel: values[2]!, assume: pricing.assume, smart: pricing.smart, disabled: disabled.value }
}

defineExpose({ read })
</script>

<template>
  <div class="connections-fields">
    <div class="connections-field">
      <label class="connections-label" :for="`${id}-cap`">Request cap (optional)</label>
      <input :id="`${id}-cap`" ref="cap" type="number" name="max_requests" min="2" max="200" step="1" inputmode="numeric"
        placeholder="All eligible routes" autocomplete="off" :aria-describedby="`${id}-cap-hint`" :aria-invalid="invalid === 'cap' || undefined" @input="onLimit" />
      <span :id="`${id}-cap-hint`" class="connections-hint small muted">2 to 200, or blank for every eligible route.</span>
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
      <span :id="`${id}-parallel-hint`" class="connections-hint small muted">1 to 16. A provider with one account runs one at a time.</span>
    </div>
  </div>
  <div class="bench-checks" role="group" aria-label="Route options">
    <label class="bench-check"><input v-model="disabled" type="checkbox" @change="onLimit" /> Include disabled routes (their service may refuse them)</label>
    <label class="bench-check"><input v-model="pricing.assume" type="checkbox" @change="onPricing" /> Benchmark assumed-free routes (may incur charges)</label>
    <label class="bench-check"><input v-model="pricing.smart" type="checkbox" :disabled="!pricing.assume" @change="onPricing" /> Allow passing assumed-free routes in Smart (may incur charges)</label>
  </div>
</template>
