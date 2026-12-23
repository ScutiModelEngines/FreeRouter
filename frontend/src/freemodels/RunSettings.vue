<script setup lang="ts">
import { reactive, ref, useId } from 'vue'

const emit = defineEmits<{ changed: [message: string] }>()

const id = useId()
const pricing = reactive({ assume: false, smart: false })
const disabled = ref(false)
const invalid = ref(false)
const cap = ref<HTMLInputElement>()
const timeout = ref(60)
const parallel = ref(4)

function onLimit() {
  invalid.value = false
  emit('changed', 'Settings changed. Preview again before starting.')
}

function onPricing() {
  if (!pricing.assume) pricing.smart = false
  emit('changed', 'Pricing options changed. Preview again.')
}

/** The checked settings, or the message of a bad request cap, which is focused. */
function read(): { error: string } | { cap: number | null; timeout: number; parallel: number; assume: boolean; smart: boolean; disabled: boolean } {
  const input = cap.value!
  const text = input.value.trim()
  const blank = !text && !input.validity.badInput
  if (!blank && (!/^\d+$/.test(text) || Number(text) < 2 || Number(text) > 200)) {
    invalid.value = true
    input.focus()
    return { error: 'Request cap must be a whole number from 2 to 200.' }
  }
  invalid.value = false
  return { cap: blank ? null : Number(text), timeout: timeout.value, parallel: parallel.value, assume: pricing.assume, smart: pricing.smart, disabled: disabled.value }
}

defineExpose({ read })
</script>

<template>
  <div class="connections-fields bench-settings">
    <div class="connections-field">
      <label class="connections-label" :for="`${id}-cap`">Request cap (optional)</label>
      <input :id="`${id}-cap`" ref="cap" type="number" name="max_requests" min="2" max="200" step="1" inputmode="numeric"
        placeholder="All eligible routes" autocomplete="off" :aria-describedby="`${id}-cap-hint`" :aria-invalid="invalid || undefined" @input="onLimit" />
      <span :id="`${id}-cap-hint`" class="connections-hint small muted">2 to 200, or blank for every eligible route.</span>
    </div>
    <div class="connections-field">
      <label class="connections-label" :for="`${id}-timeout`">Timeout (seconds)</label>
      <div class="slider">
        <input :id="`${id}-timeout`" v-model.number="timeout" type="range" name="timeout_seconds" min="5" max="600" step="5" autocomplete="off"
          :aria-describedby="`${id}-timeout-hint`" @input="onLimit" />
        <output class="number" :for="`${id}-timeout`">{{ timeout }}</output>
      </div>
      <span :id="`${id}-timeout-hint`" class="connections-hint small muted">Per request. 5 to 600, in steps of 5.</span>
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
.slider output { min-width: 3ch; font-weight: 600; text-align: end; }
@media (max-width: 767px) { .slider input[type=range], .slider input[type=range]:focus { height: 44px; } }
</style>
