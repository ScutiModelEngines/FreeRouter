<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, useId, watch } from 'vue'
import type { MediaKind } from '../api/api'
import { errorText, providerLabel, useApi } from '../dashboard/util'
import AppDialog from '../ui/AppDialog.vue'
import Icon from '../ui/Icon.vue'
import { press } from '../ui/usePress'
import { SAMPLES, shown } from './samples'
import type { Shown } from './samples'

const props = defineProps<{ kind?: MediaKind }>()
const emit = defineEmits<{ tested: [] }>()
const open = defineModel<boolean>('open', { required: true })

const api = useApi()
const id = useId()
const sample = computed(() => props.kind && SAMPLES[props.kind.id])
const values = reactive<Record<string, string>>({})
const file = ref<File>()
const result = ref<Shown>()
const note = ref('')
const error = ref('')
const busy = ref(false)
const opened = ref(0) // a new form, so its button is not still showing the last result
const button = ref<HTMLButtonElement>()
let running: AbortController | undefined

function clear() {
  for (const address of [result.value?.audio, result.value?.video]) if (address?.startsWith('blob:')) URL.revokeObjectURL(address)
  result.value = undefined
  note.value = error.value = ''
}
watch(open, (now) => {
  running?.abort()
  clear()
  if (!now) return
  file.value = undefined
  opened.value++
  for (const field of sample.value!.fields) values[field.name] = field.value
})
onBeforeUnmount(() => { running?.abort(); clear() })

async function run() {
  if (busy.value) return
  clear()
  if (sample.value!.file && !file.value) {
    error.value = 'Choose a file first.'
    return
  }
  const kind = props.kind!, body = sample.value!.body(values)
  const mine = running = new AbortController()
  let sent: Record<string, unknown> | FormData = body
  if (file.value) {
    sent = new FormData()
    sent.append('file', file.value)
  }
  const started = performance.now()
  await press(button.value!, async () => {
    busy.value = true
    try {
      const { blob, provider } = await api.testMedia(kind.id, sent, mine.signal)
      const answer = await shown(kind.id, blob, body)
      if (mine.signal.aborted) return
      result.value = answer
      note.value = `${provider ? providerLabel(provider) : 'FreeRouter'} answered in ${((performance.now() - started) / 1000).toFixed(1)} seconds.`
    } catch (caught) {
      if (!mine.signal.aborted) error.value = errorText(caught)
      throw caught
    } finally {
      busy.value = false
      emit('tested')
    }
  }, { lazy: true, loading: 'Running', done: 'Answered', fail: 'Failed' })
}
</script>

<template>
  <AppDialog v-model:open="open" data-size="medium" :labelledby="`${id}-title`">
    <div class="row spread">
      <h2 :id="`${id}-title`">Test {{ kind?.label }}</h2>
      <button class="icon-button" type="button" aria-label="Close" title="Close" @click="open = false"><Icon name="close" /></button>
    </div>
    <div class="dialog-body">
      <form v-if="sample" :key="opened" class="form" novalidate @submit.prevent="run">
        <div v-for="(field, index) in sample.fields" :key="`${kind?.id} ${field.name}`" class="connections-field">
          <label class="connections-label" :for="`${id}-${field.name}`">{{ field.label }}</label>
          <textarea v-if="field.rows" :id="`${id}-${field.name}`" v-model="values[field.name]" :rows="field.rows" :autofocus="!index" />
          <input v-else :id="`${id}-${field.name}`" v-model="values[field.name]" type="text" autocomplete="off" :autofocus="!index">
        </div>
        <div v-if="sample.file" class="connections-field">
          <label class="connections-label" :for="`${id}-file`">File</label>
          <input :id="`${id}-file`" type="file" :accept="sample.file" autofocus @change="file = ($event.target as HTMLInputElement).files?.[0]">
        </div>
        <div class="run">
          <p class="small muted grow">Uses one request of a free quota.{{ kind?.id === 'video' ? ' A video can take 5 minutes; keep this open.' : '' }}</p>
          <button ref="button" class="primary" type="submit">Run test</button>
        </div>
      </form>
      <section class="answer" aria-label="Answer" aria-live="polite" :aria-busy="busy">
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
        <p v-else class="small muted">The answer appears here.</p>
      </section>
    </div>
  </AppDialog>
</template>

<style scoped>
.form { display: grid; gap: 12px; }
.run { display: flex; align-items: center; gap: 12px; }
.run p { margin: 0; }
.primary { min-width: 104px; }
.answer { display: grid; align-content: start; gap: 8px; min-height: 180px; padding: 12px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); }
.answer p { margin: 0; overflow-wrap: anywhere; }
.answer pre { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.answer :is(img, video) { max-width: 100%; max-height: 320px; border-radius: var(--radius); }
.answer audio { width: 100%; }
.waiting { min-height: 154px; border-radius: var(--radius); background: var(--hover); animation: freemodels-pulse 1.2s ease-in-out infinite; }
</style>
