<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, useId } from 'vue'
import type { MediaKind } from '../api/api'
import { errorText, providerLabel, useApi } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import { press } from '../ui/usePress'
import { SAMPLES, shown } from './samples'
import type { Shown } from './samples'
import { modelName, stateOf } from './state'

const props = defineProps<{ kind: MediaKind }>()
const emit = defineEmits<{ tested: []; choose: [] }>()

const api = useApi()
const id = useId()
const sample = SAMPLES[props.kind.id] // one instance per kind
const state = computed(() => stateOf(props.kind))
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
  }, { lazy: true, loading: 'Running', done: 'Answered', fail: 'Failed' })
}
</script>

<template>
  <section class="bench" :aria-labelledby="`${id}-title`">
    <header>
      <div class="what">
        <h3 :id="`${id}-title`">{{ kind.label }}</h3>
        <code class="small muted">{{ kind.path }}</code>
      </div>
      <p class="state"><span class="dot" :class="state.dot" aria-hidden="true" />{{ state.text }}</p>
      <div class="model">
        <div>
          <p class="name" :title="kind.current?.model_id">{{ kind.current ? modelName(kind.current) : 'No model' }}</p>
          <p class="small muted">{{ kind.current ? `${providerLabel(kind.current.router)} · ${kind.chosen ? 'chosen' : 'automatic'}` : `${kind.options} to choose from` }}</p>
        </div>
        <button class="icon-button" type="button" aria-haspopup="dialog" :disabled="!kind.options" :aria-label="`Choose the ${kind.label} model`" title="Choose model" @click="emit('choose')"><Icon name="edit" /></button>
      </div>
    </header>
    <form novalidate @submit.prevent="run">
      <div class="inputs">
        <div v-for="field in sample.fields" :key="field.name" class="connections-field">
          <label class="connections-label" :for="`${id}-${field.name}`">{{ field.label }}</label>
          <textarea v-if="field.rows" :id="`${id}-${field.name}`" v-model="values[field.name]" :rows="field.rows + 3" />
          <input v-else :id="`${id}-${field.name}`" v-model="values[field.name]" type="text" autocomplete="off">
        </div>
        <!-- The invisible input covers the box, so a dropped file lands on it. -->
        <label v-if="sample.file" class="drop">
          <Icon :name="`m-${kind.id}`" />
          <strong>{{ file?.name ?? 'Choose a file or drop it here' }}</strong>
          <span class="small muted">{{ file ? `${Math.ceil(file.size / 1024).toLocaleString()} KB, press to change` : kind.id === 'ocr' ? 'Image or PDF' : 'Audio' }}</span>
          <input type="file" :accept="sample.file" aria-label="File" @change="file = ($event.target as HTMLInputElement).files?.[0]">
        </label>
      </div>
      <div class="run">
        <p class="small muted grow">Uses one request of your quota.{{ kind.id === 'video' ? ' A video can take 5 minutes; stay on this page.' : '' }}</p>
        <button v-if="kind.current" ref="button" class="primary" type="submit">Run test</button>
        <button v-else-if="kind.options" class="primary" type="button" aria-haspopup="dialog" @click="emit('choose')">Choose model</button>
      </div>
    </form>
    <section class="answer" aria-label="Answer" aria-live="polite" :aria-busy="busy">
      <p v-if="error" class="error">{{ error }}</p>
      <div v-else-if="busy" class="waiting" role="status"><span class="sr-only">Waiting for the answer</span></div>
      <template v-else-if="result">
        <p class="small muted">{{ note }}</p>
        <img v-if="result.image" :src="result.image" alt="The image from the test">
        <audio v-else-if="result.audio" :src="result.audio" controls />
        <video v-else-if="result.video" :src="result.video" controls />
        <a v-else-if="result.link" :href="result.link" target="_blank" rel="noreferrer">Open the result</a>
        <pre v-else>{{ result.text }}</pre>
      </template>
      <p v-else class="empty small muted">The answer appears here.</p>
    </section>
  </section>
</template>

<style scoped>
.bench { container-type: inline-size; display: grid; grid-template: auto minmax(0, 1fr) / minmax(0, 1fr) minmax(0, 1.2fr); min-width: 0; min-height: 0; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); overflow: clip; }
header { grid-column: 1 / -1; display: flex; align-items: center; flex-wrap: wrap; gap: 8px 24px; padding: 12px var(--gutter); border-bottom: 1px solid var(--line); }
p { margin: 0; }
h3 { font-size: 18px; line-height: 1.3; }
.state { display: flex; align-items: center; gap: 8px; }
.model { display: flex; align-items: center; gap: 8px; min-width: 0; margin-inline-start: auto; }
.model > div { min-width: 0; text-align: end; }
.name { font-weight: 600; overflow-wrap: anywhere; }
form { display: flex; flex-direction: column; min-height: 0; border-inline-end: 1px solid var(--line); }
.inputs { flex: 1; display: flex; flex-direction: column; gap: 12px; min-height: 0; padding: var(--gutter) calc(var(--gutter) - var(--sb)) var(--gutter) var(--gutter); overflow-y: auto; scrollbar-gutter: stable; }
.inputs :is(input, textarea) { background: var(--panel); }
.inputs :is(input, textarea):focus { background: var(--hover); }
.drop { position: relative; flex: 1; display: grid; place-content: center; justify-items: center; gap: 4px; min-height: 180px; padding: 16px; border: 1px dashed var(--edge); border-radius: var(--radius); background: var(--panel); text-align: center; overflow-wrap: anywhere; transition: background-color .12s; }
.drop:hover { background: var(--hover); }
.drop:has(:focus-visible) { outline: 2px solid var(--focus); outline-offset: 2px; }
.drop .icon { width: 28px; height: 28px; margin-block-end: 4px; color: var(--muted); }
.drop input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }
.run { display: flex; align-items: center; gap: 12px; padding: 12px var(--gutter); border-top: 1px solid var(--line); }
.primary { min-width: 104px; }
.answer { display: flex; flex-direction: column; align-items: start; gap: 12px; min-height: 0; padding: var(--gutter) calc(var(--gutter) - var(--sb)) var(--gutter) var(--gutter); overflow-y: auto; scrollbar-gutter: stable; overflow-wrap: anywhere; }
.answer pre { width: 100%; margin: 0; white-space: pre-wrap; }
.answer :is(img, video) { max-width: 100%; max-height: 70vh; border-radius: var(--radius); }
.answer audio { width: 100%; }
.waiting { flex: 1; width: 100%; min-height: 120px; border-radius: var(--radius); background: var(--hover); animation: freemodels-pulse 1.2s ease-in-out infinite; }
.empty { margin: auto; }
@container (max-width: 480px) {
  .model { flex-basis: 100%; }
  .model > div { flex: 1; text-align: start; }
}
@media (max-width: 899px) {
  .bench { grid-template: none / minmax(0, 1fr); align-content: start; }
  form { border-inline-end: 0; border-bottom: 1px solid var(--line); }
  .answer { min-height: 220px; }
}
</style>
