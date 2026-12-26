<script setup lang="ts">
import { computed, reactive, ref, useId } from 'vue'
import RangeSlider from '../ui/RangeSlider.vue'

const emit = defineEmits<{ changed: [message: string] }>()

const id = useId()
const pricing = reactive({ assume: false, smart: false })
const disabled = ref(false)
/** The last place of the slider means no cap. A route takes up to 3 requests. */
const NO_CAP = 204
const cap = ref(NO_CAP)
const capText = computed(() => cap.value === NO_CAP ? 'All' : String(cap.value))
const timeout = ref(60)
const parallel = ref(4)

function onLimit() {
  emit('changed', 'Settings changed. Preview again before starting.')
}

function onPricing() {
  if (!pricing.assume) pricing.smart = false
  emit('changed', 'Pricing options changed. Preview again.')
}

const read = () => ({
  cap: cap.value === NO_CAP ? null : cap.value, timeout: timeout.value, parallel: parallel.value,
  assume: pricing.assume, smart: pricing.smart, disabled: disabled.value,
})

defineExpose({ read })
</script>

<template>
  <div class="connections-fields bench-settings">
    <div class="connections-field">
      <div class="row spread"><label class="connections-label" :for="`${id}-cap`">Request cap</label><output class="number" :for="`${id}-cap`">{{ capText }}</output></div>
      <RangeSlider :id="`${id}-cap`" v-model="cap" name="max_requests" :min="3" :max="NO_CAP" :step="3" autocomplete="off" :aria-valuetext="capText" :aria-describedby="`${id}-cap-hint`" @input="onLimit" />
      <span :id="`${id}-cap-hint`" class="connections-hint small muted">3 to 201. At the end: every eligible route.</span>
    </div>
    <div class="connections-field">
      <div class="row spread"><label class="connections-label" :for="`${id}-timeout`">Timeout (seconds)</label><output class="number" :for="`${id}-timeout`">{{ timeout }}</output></div>
      <RangeSlider :id="`${id}-timeout`" v-model="timeout" name="timeout_seconds" :min="5" :max="600" :step="5" autocomplete="off" :aria-describedby="`${id}-timeout-hint`" @input="onLimit" />
      <span :id="`${id}-timeout-hint`" class="connections-hint small muted">Per request. 5 to 600, in steps of 5.</span>
    </div>
    <div class="connections-field">
      <div class="row spread"><label class="connections-label" :for="`${id}-parallel`">Parallel routes</label><output class="number" :for="`${id}-parallel`">{{ parallel }}</output></div>
      <RangeSlider :id="`${id}-parallel`" v-model="parallel" name="parallel" :min="1" :max="16" autocomplete="off" :aria-describedby="`${id}-parallel-hint`" @input="onLimit" />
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
output { font-weight: 600; }
</style>
