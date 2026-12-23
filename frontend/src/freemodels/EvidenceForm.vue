<script setup lang="ts">
import { inject, reactive, ref, useId } from 'vue'
import { transportKey } from '../api/api'
import { press } from '../ui/usePress'
import { errorText, ROUTER_OPTIONS, TIER_OPTIONS } from './constants'

const emit = defineEmits<{ saved: [] }>()
const api = inject(transportKey)!
const id = useId()

const form = reactive({ router: 'omniroute', model: '', upstream: '', tier: 'heavy', until: '' })
const status = ref('')
const error = ref('')
const invalid = ref('')
const button = ref<HTMLButtonElement>()
const label = ref<HTMLSpanElement>()

function check(): [string, string] | null {
  if (!form.model.trim()) return ['model', "Enter the route's model ID."]
  if (!form.upstream.trim()) return ['upstream', "Enter the route's upstream ID."]
  if (!form.until) return ['until', 'Choose when the free verification ends.']
  const time = new Date(form.until).getTime()
  if (!Number.isFinite(time)) return ['until', 'Choose a valid date and time.']
  if (Math.floor(time / 1000) <= Math.floor(Date.now() / 1000)) return ['until', 'Choose a time in the future.']
  return null
}

async function submit() {
  if (!button.value || button.value.dataset.pressing !== undefined) return
  status.value = error.value = invalid.value = ''
  const problem = check()
  if (problem) {
    ;[invalid.value, error.value] = problem
    document.getElementById(`${id}-${problem[0]}`)?.focus()
    return
  }
  const model = form.model.trim()
  const result = await press(button.value, () => api.putFreeModelsEvidence({
    router: form.router, model_id: model, upstream_id: form.upstream.trim(),
    tier: form.tier, free_verified_until: Math.floor(new Date(form.until).getTime() / 1000),
  }), { lazy: true, loading: 'Saving', done: 'Saved', label: label.value })
  if (!result) return
  if (!result.ok) {
    error.value = errorText(result.error)
    return
  }
  status.value = `Evidence saved for ${model}.`
  emit('saved')
}
</script>

<template>
  <form class="freemodels-evidence-form" novalidate @submit.prevent="submit">
    <div class="connections-fields pair">
      <div class="connections-field">
        <label class="connections-label" :for="`${id}-router`">Provider</label>
        <select :id="`${id}-router`" v-model="form.router" name="router">
          <option v-for="[value, text] in ROUTER_OPTIONS" :key="value" :value="value">{{ text }}</option>
        </select>
      </div>
      <div class="connections-field">
        <label class="connections-label" :for="`${id}-tier`">Tier</label>
        <select :id="`${id}-tier`" v-model="form.tier" name="tier">
          <option v-for="[value, text] in TIER_OPTIONS" :key="value" :value="value">{{ text }}</option>
        </select>
      </div>
      <div class="connections-field wide">
        <label class="connections-label" :for="`${id}-model`">Model ID</label>
        <input :id="`${id}-model`" v-model="form.model" type="text" name="model_id" autofocus placeholder="model id" autocomplete="off" spellcheck="false"
          :aria-invalid="invalid === 'model' || undefined" :aria-describedby="invalid === 'model' ? `${id}-error` : undefined" @input="invalid = ''" />
      </div>
      <div class="connections-field wide">
        <label class="connections-label" :for="`${id}-upstream`">Upstream ID</label>
        <input :id="`${id}-upstream`" v-model="form.upstream" type="text" name="upstream_id" placeholder="upstream id" autocomplete="off" spellcheck="false"
          :aria-invalid="invalid === 'upstream' || undefined" :aria-describedby="invalid === 'upstream' ? `${id}-error` : undefined" @input="invalid = ''" />
      </div>
      <div class="connections-field wide">
        <label class="connections-label" :for="`${id}-until`">Free verified until</label>
        <input :id="`${id}-until`" v-model="form.until" type="datetime-local" name="free_verified_until" autocomplete="off"
          :aria-describedby="`${id}-hint`" :aria-invalid="invalid === 'until' || undefined" @input="invalid = ''" />
        <span :id="`${id}-hint`" class="connections-hint small muted">Local time. Must be in the future and within seven days.</span>
      </div>
    </div>
    <div class="evidence-note">
      <p class="small muted" role="status" :hidden="!status">{{ status }}</p>
      <p :id="`${id}-error`" class="small error" role="alert" :hidden="!error">{{ error }}</p>
    </div>
    <div class="dialog-actions">
      <button ref="button" class="primary" type="submit"><span ref="label">Save evidence</span></button>
    </div>
  </form>
</template>

<style scoped>
/* Room for two lines, so a message never changes the size of the modal. */
.evidence-note { min-height: 2lh; font-size: 12px; overflow-wrap: anywhere; }
.dialog-actions { margin: 0; }
</style>
