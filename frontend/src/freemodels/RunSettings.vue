<script setup lang="ts">
import { reactive, ref, useId } from 'vue'

const emit = defineEmits<{ changed: [message: string] }>()

const id = useId()
const pricing = reactive({ assume: false, smart: false })
const disabled = ref(false)
const invalid = ref('')
const cap = ref<HTMLInputElement>()
const timeout = ref<HTMLInputElement>()
const parallel = ref(4)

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
  return { cap: values[0], timeout: values[1]!, parallel: parallel.value, assume: pricing.assume, smart: pricing.smart, disabled: disabled.value }
}

defineExpose({ read })
</script>

<template>
  <div class="connections-fields bench-settings">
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
      <div class="slider">
        <input :id="`${id}-parallel`" v-model.number="parallel" type="range" name="parallel" min="1" max="16" autocomplete="off"
          :aria-describedby="`${id}-parallel-hint`" @input="onLimit" />
        <output class="number" :for="`${id}-parallel`">{{ parallel }}</output>
      </div>
      <span :id="`${id}-parallel-hint`" class="connections-hint small muted">1 to 16. A provider with one account runs one at a time.</span>
    </div>
    <label class="bench-check bench-option">
      <span class="connections-label">Include disabled routes<span class="connections-hint small muted">Their service may refuse them.</span></span>
      <input v-model="disabled" type="checkbox" role="switch" @change="onLimit" />
    </label>
    <label class="bench-check bench-option">
      <span class="connections-label">Test assumed-free routes<span class="connections-hint small muted">May incur charges.</span></span>
      <input v-model="pricing.assume" type="checkbox" role="switch" @change="onPricing" />
    </label>
    <label class="bench-check bench-option" :title="pricing.assume ? undefined : 'Turn on Test assumed-free routes first'">
      <span class="connections-label">Allow them in Smart<span class="connections-hint small muted">Assumed-free routes that pass. May incur charges.</span></span>
      <input v-model="pricing.smart" type="checkbox" role="switch" :disabled="!pricing.assume" @change="onPricing" />
    </label>
  </div>
</template>

<style scoped>
.slider { display: flex; align-items: center; gap: 12px; min-height: 36px; }
.slider input[type=range], .slider input[type=range]:focus { flex: 1; min-width: 0; height: 36px; min-height: 0; margin: 0; padding: 0; border: 0; background: none; accent-color: var(--accent); cursor: pointer; }
.slider output { min-width: 2ch; font-weight: 600; text-align: end; }
@media (max-width: 767px) { .slider input[type=range], .slider input[type=range]:focus { height: 44px; } }
</style>
