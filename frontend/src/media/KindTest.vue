<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, useId } from 'vue'
import type { MediaKind } from '../api/api'
import { errorText, providerLabel, useApi } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import { narrow } from '../ui/narrow'
import { press } from '../ui/usePress'
import './playground.css'
import { SAMPLES, shown } from './samples'
import type { Shown } from './samples'
import { modelName, stateOf } from './state'

const props = defineProps<{ kind: MediaKind }>()
const emit = defineEmits<{ tested: []; choose: [] }>()

const api = useApi()
const id = useId()
const sample = SAMPLES[props.kind.id] // one instance per kind
const state = computed(() => stateOf(props.kind))
const model = computed(() => props.kind.current ? props.kind.chosen ? modelName(props.kind.current) : 'Automatic' : props.kind.options ? 'Choose model' : 'No model')
const values = reactive<Record<string, string>>(Object.fromEntries(sample.fields.map((field) => [field.name, field.value])))
const file = ref<File>()
const result = ref<Shown>()
const note = ref('')
const error = ref('')
const busy = ref(false)
const button = ref<HTMLButtonElement>()
const running = new AbortController()

function clear() {
  for (const address of [result.value?.audio, result.value?.video]) if (address?.startsWith('blob:')) URL.revokeObjectURL(address)
  result.value = undefined
  note.value = error.value = ''
}
onBeforeUnmount(() => { running.abort(); clear() })

async function run() {
  if (busy.value) return
  if (sample.file && !file.value) {
    clear()
    error.value = 'Choose a file first.'
    return
  }
  if (narrow.value) (document.activeElement as HTMLElement | null)?.blur() // the keyboard would cover the answer
  const body = sample.body(values)
  let sent: Record<string, unknown> | FormData = body
  if (file.value) {
    sent = new FormData()
    sent.append('file', file.value)
  }
  const started = performance.now()
  await press(button.value!, async () => {
    clear()
    busy.value = true
    try {
      const { blob, provider } = await api.testMedia(props.kind.id, sent, running.signal)
      const answer = await shown(props.kind.id, blob, body)
      if (running.signal.aborted) return
      result.value = answer
      note.value = `${provider ? providerLabel(provider) : 'FreeRouter'} answered in ${((performance.now() - started) / 1000).toFixed(1)} seconds.`
    } catch (caught) {
      if (!running.signal.aborted) error.value = errorText(caught)
      throw caught
    } finally {
      busy.value = false
      if (!running.signal.aborted) emit('tested')
    }
  }, { lazy: true, tip: 'Answered' })
}
</script>

<template>
  <section class="play" :aria-label="kind.label">
    <header class="play-bar">
      <slot />
      <button class="play-pick" type="button" aria-haspopup="dialog" :disabled="!kind.options" :aria-label="`Choose the ${kind.label} model, now ${model}`" :title="state.text" @click="emit('choose')">
        <span v-if="state.dot === 'fail'" class="dot fail" /><span>{{ model }}</span>
      </button>
    </header>
    <section class="play-view answer" aria-label="Answer" aria-live="polite" :aria-busy="busy">
      <p v-if="error" class="error">{{ error }}</p>
      <div v-else-if="busy" class="waiting" role="status"><span class="sr-only">Waiting for the answer</span></div>
      <template v-else-if="result">
        <img v-if="result.image" :src="result.image" alt="The image from the test">
        <audio v-else-if="result.audio" :src="result.audio" controls />
        <video v-else-if="result.video" :src="result.video" controls />
        <a v-else-if="result.link" :href="result.link" target="_blank" rel="noreferrer">Open the result</a>
        <pre v-else>{{ result.text }}</pre>
        <p class="small muted">{{ note }}</p>
      </template>
      <p v-else class="play-empty"><Icon :name="`m-${kind.id}`" />{{ sample.ask }}</p>
      <p v-if="busy && kind.id === 'video'" class="small muted">A video can take 5 minutes. Stay on this page.</p>
    </section>
    <form class="play-form" novalidate @submit.prevent="run">
      <div class="play-box">
        <div class="play-fields inputs">
          <template v-for="field in sample.fields" :key="field.name">
            <label :for="`${id}-${field.name}`" :class="{ 'sr-only': sample.fields.length === 1 }">{{ field.label }}</label>
            <textarea v-if="field.rows" :id="`${id}-${field.name}`" v-model="values[field.name]" :rows="field.rows" :placeholder="field.label" />
            <input v-else :id="`${id}-${field.name}`" v-model="values[field.name]" type="text" autocomplete="off" :placeholder="field.label">
          </template>
          <!-- The invisible input covers the box, so a dropped file lands on it. -->
          <label v-if="sample.file" class="drop">
            <Icon name="plus" /><span>{{ file?.name ?? (kind.id === 'ocr' ? 'Choose an image or PDF' : 'Choose an audio file') }}</span>
            <input type="file" :accept="sample.file" aria-label="File" @change="file = ($event.target as HTMLInputElement).files?.[0]">
          </label>
        </div>
        <button v-if="kind.current" ref="button" class="icon-button primary" type="submit" aria-label="Run test" title="Run test"><Icon name="send" /></button>
        <button v-else-if="kind.options" class="primary" type="button" aria-haspopup="dialog" @click="emit('choose')">Choose model</button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.answer { align-items: start; }
.answer pre { width: 100%; padding: 0; background: none; font: inherit; font-size: 14px; line-height: 1.6; white-space: pre-wrap; }
.answer :is(img, video) { max-width: 100%; max-height: 70vh; border-radius: var(--radius); }
.answer audio { width: 100%; }
.waiting { flex: 1; width: 100%; min-height: 80px; border-radius: var(--radius); background: var(--hover); animation: freemodels-pulse 1.2s ease-in-out infinite; }
.play-fields > .drop { position: relative; display: flex; align-items: center; gap: 10px; min-height: 48px; padding: 8px 14px; border-radius: var(--radius); font-size: 15px; }
.drop:hover { color: var(--text); }
.drop:has(:focus-visible) { outline: 2px solid var(--focus); outline-offset: 2px; }
.drop span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.drop input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }
</style>
