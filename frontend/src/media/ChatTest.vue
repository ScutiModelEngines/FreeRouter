<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, useId } from 'vue'
import type { ChatMessage, ChatProgress, FreeModel } from '../api/api'
import { errorText, providerLabel, useApi } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import MarkdownText from './MarkdownText.vue'

const props = defineProps<{ models?: FreeModel[]; failed: string }>()
const emit = defineEmits<{ retry: [] }>()

const api = useApi()
const id = useId()
const GROUPS = ['Smart tiers', 'Pinned models', 'Other models']
const groups = computed(() => GROUPS
  .map((label, group) => ({ label, models: props.models?.filter((model) => model.available && (model.group ?? 2) === group) ?? [] }))
  .filter((group) => group.models.length))
const picked = ref('')
const model = computed({
  get: () => {
    const first = groups.value[0]?.models ?? []
    return picked.value || (first.find((item) => item.id === 'freemodels-light') ?? first[0])?.id || '' // Light has the most routes
  },
  set: (value) => { picked.value = value },
})
const state = computed(() => !props.models ? { text: props.failed ? 'Models not loaded' : 'Loading models…', dot: props.failed ? 'fail' : '' }
  : model.value ? { text: 'Ready', dot: 'ok' } : { text: 'No route is ready', dot: 'fail' })

interface Shown extends ChatMessage { note?: string; progress?: ChatProgress }
const thread = ref<Shown[]>([])
const text = ref('')
const error = ref('')
const lost = ref<ChatProgress['failed']>([])
const REASONS: Record<string, string> = { timeout: 'did not answer', rate_limited: 'is at its limit', rejected: 'refused the request' }
const reason = (item: ChatProgress['failed'][number]) =>
  `${providerLabel(item.router)} · ${item.model_id} ${REASONS[item.outcome] ?? 'failed'} (${(item.ms / 1000).toFixed(1)} s)`
const running = ref<AbortController>()
const list = ref<HTMLElement>()
const field = ref<HTMLTextAreaElement>()
onBeforeUnmount(() => running.value?.abort())

/** Follows the answer, unless the reader scrolled up. */
async function follow(always = false) {
  const box = list.value
  if (!box || (!always && box.scrollHeight - box.scrollTop - box.clientHeight > 60)) return
  await nextTick()
  box.scrollTop = box.scrollHeight
}

async function send() {
  const content = text.value.trim()
  if (!content || !model.value || running.value) return
  const mine = running.value = new AbortController()
  const started = performance.now()
  const seconds = () => ((performance.now() - started) / 1000).toFixed(1)
  const messages = [...thread.value.map(({ role, content }) => ({ role, content })), { role: 'user' as const, content }]
  const answer = reactive<Shown>({ role: 'assistant', content: '' })
  thread.value.push({ role: 'user', content }, answer)
  text.value = error.value = ''
  lost.value = []
  void follow(true)
  try {
    await api.chat(model.value, messages, (part) => { answer.content = (answer.content + part).trimStart(); void follow() },
      (progress) => { answer.progress = progress; void follow() }, mine.signal)
    if (!answer.content.trim()) throw new Error('The model sent an empty answer.')
    const route = answer.progress?.route
    answer.note = `${route ? `${providerLabel(route.router)} · ${route.model_id} · ` : ''}${seconds()} seconds`
  } catch (caught) {
    if (!mine.signal.aborted) error.value = errorText(caught)
    if (answer.content.trim()) answer.note = mine.signal.aborted ? `Stopped after ${seconds()} seconds` : 'The answer broke off'
    else if (thread.value.includes(answer)) {
      thread.value.splice(-2) // the question goes back, so it can be sent again
      text.value ||= content
      if (!mine.signal.aborted) lost.value = answer.progress?.failed ?? []
    }
  } finally {
    if (running.value === mine) running.value = undefined
    void follow()
  }
}

function clear() {
  running.value?.abort()
  running.value = undefined
  thread.value = []
  error.value = ''
  lost.value = []
  field.value?.focus()
}
function enter(event: KeyboardEvent) {
  if (event.shiftKey || event.isComposing) return
  event.preventDefault()
  void send()
}
</script>

<template>
  <section class="chat" :aria-labelledby="`${id}-title`">
    <header>
      <div class="what">
        <h3 :id="`${id}-title`">Chat</h3>
        <code class="small muted">/v1/messages</code>
      </div>
      <p class="state"><span class="dot" :class="state.dot" aria-hidden="true" />{{ state.text }}</p>
      <button v-if="failed && !models" class="secondary" type="button" @click="emit('retry')">Retry</button>
      <div class="model">
        <select v-model="model" aria-label="Model" :disabled="!groups.length">
          <option v-if="!groups.length" value="">{{ state.text }}</option>
          <optgroup v-for="group in groups" :key="group.label" :label="group.label">
            <option v-for="item in group.models" :key="item.id" :value="item.id">{{ item.label }}</option>
          </optgroup>
        </select>
        <button class="icon-button" type="button" aria-label="New chat" title="New chat" :disabled="!thread.length" @click="clear"><Icon name="plus" /></button>
      </div>
    </header>
    <div ref="list" class="thread" tabindex="0" role="log" aria-label="Chat" :aria-busy="!!running">
      <p v-if="!thread.length" class="empty small muted">Send a message to see which route answers and how fast.</p>
      <div v-for="(item, index) in thread" :key="index" class="message" :class="{ mine: item.role === 'user' }">
        <h4 class="sr-only">{{ item.role === 'user' ? 'You' : 'Answer' }}</h4>
        <ul v-if="item.progress?.failed.length" class="failed small" aria-label="Routes that failed">
          <li v-for="(one, at) in item.progress.failed" :key="at">{{ reason(one) }}</li>
        </ul>
        <MarkdownText v-if="item.content && item.role === 'assistant'" :text="item.content" />
        <p v-else-if="item.content" class="text">{{ item.content }}</p>
        <p v-else class="waiting small muted" role="status"><span class="spinner" /> <span>{{ item.progress?.route ? `Asking ${providerLabel(item.progress.route.router)} · ${item.progress.route.model_id}…` : 'Waiting for a route…' }}</span></p>
        <p v-if="item.note" class="small muted">{{ item.note }}</p>
      </div>
    </div>
    <form novalidate @submit.prevent="send">
      <div v-if="error" class="error" role="alert">
        <p>{{ error }}</p>
        <ul v-if="lost.length" class="failed small"><li v-for="(one, at) in lost" :key="at">{{ reason(one) }}</li></ul>
      </div>
      <textarea ref="field" v-model="text" rows="3" aria-label="Message" placeholder="Message" @keydown.enter="enter" />
      <div class="run">
        <p class="small muted grow">Uses your quota. This chat is not saved.</p>
        <button v-if="running" class="secondary" type="button" @click="running.abort()">Stop</button>
        <button v-else class="primary" type="submit" :disabled="!model || !text.trim()">Send</button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.chat { container-type: inline-size; display: grid; grid-template: auto minmax(0, 1fr) auto / minmax(0, 1fr); min-width: 0; min-height: 0; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); overflow: clip; }
header { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 24px; padding: 12px var(--gutter); border-bottom: 1px solid var(--line); }
p { margin: 0; }
h3 { font-size: 18px; line-height: 1.3; }
.state { display: flex; align-items: center; gap: 8px; }
.model { display: flex; align-items: center; gap: 8px; min-width: 0; margin-inline-start: auto; }
.model select { width: 260px; min-width: 0; background: var(--panel); }
.thread { display: flex; flex-direction: column; gap: 16px; min-height: 0; padding: var(--gutter) calc(var(--gutter) - var(--sb)) var(--gutter) var(--gutter); overflow-y: auto; scrollbar-gutter: stable; }
.thread:focus-visible { outline-offset: -2px; }
.message { display: grid; gap: 4px; }
.text { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.6; }
.mine .text { justify-self: end; max-width: 80%; padding: 8px 12px; border-radius: var(--radius); background: var(--hover); }
.failed { max-height: 120px; margin: 0; padding: 0; overflow-y: auto; scrollbar-gutter: stable; list-style: none; color: var(--error); overflow-wrap: anywhere; }
.waiting { overflow-wrap: anywhere; display: flex; align-items: center; gap: 8px; }
.empty { margin: auto; }
form { display: grid; gap: 12px; padding: 12px var(--gutter); border-top: 1px solid var(--line); }
textarea { width: 100%; padding: 8px 10px; border: 1px solid var(--edge); background: var(--panel); resize: none; }
textarea:focus { background: var(--hover); }
.run { display: flex; align-items: center; gap: 12px; }
.run button { min-width: 88px; }
@container (max-width: 480px) {
  .model { flex-basis: 100%; }
  .model select { flex: 1; }
}
@media (max-width: 899px) {
  textarea, .model select { font-size: 16px; }
}
</style>
