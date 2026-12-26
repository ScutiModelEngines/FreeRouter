<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import { press } from '../ui/usePress'
import { errorText } from './util'

/** The OpenLLM models that count as free, one ID on each line. */
const props = defineProps<{ models: string[]; save: (models: string[]) => Promise<void> }>()

const id = useId()
const text = ref(props.models.join('\n'))
const saved = ref(text.value)
const error = ref('')
const button = ref<HTMLButtonElement>()
const models = computed(() => text.value.split('\n').map((line) => line.trim()).filter(Boolean))

async function submit() {
  error.value = ''
  const sent = text.value
  const result = await press(button.value!, () => props.save(models.value), { lazy: true, loading: 'Saving', done: 'Saved' })
  if (result?.ok) saved.value = sent
  else if (result) error.value = errorText(result.error)
}
</script>

<template>
  <form class="free-models" @submit.prevent="submit">
    <div class="connections-field">
      <label class="connections-label" :for="id">Free models</label>
      <textarea :id="id" v-model="text" name="free_models" rows="6" autocomplete="off" autocapitalize="off" spellcheck="false" :aria-describedby="`${id}-hint`" :aria-invalid="Boolean(error)" />
      <span :id="`${id}-hint`" class="connections-hint small muted">One model ID on each line. OpenLLM lists no price for them, so Smart trusts this list. If a listed model costs money, you pay.</span>
      <p v-if="error" class="field-error" role="alert">{{ error }}</p>
    </div>
    <button ref="button" type="submit" class="secondary" :disabled="text === saved">Save list</button>
  </form>
</template>

<style scoped>
.free-models { display: grid; gap: 10px; justify-items: start; }
.connections-field { width: 100%; }
</style>
