<script setup lang="ts">
import { computed, ref } from 'vue'
import type { SessionTurn, TurnLabel } from '../api/api'
import { errorText, millis, providerLabel, useApi, when } from '../dashboard/util'
import { press } from '../ui/usePress'
import ContentBlocks from './ContentBlocks.vue'
import { LABELS } from './format'

const props = defineProps<{ turn: SessionTurn }>()
const emit = defineEmits<{ labelled: [label: TurnLabel | null, note: string | null] }>()

const api = useApi()
const note = ref(props.turn.note ?? '')
const error = ref('')
const busy = ref(false)
const showSetup = ref(false)
const saveButton = ref<HTMLButtonElement>()

const usage = computed(() => Object.entries(props.turn.usage ?? {})
  .filter(([, value]) => typeof value === 'number').map(([name, value]) => `${name.replace(/_/g, ' ')} ${value}`).join(' · '))
const messages = computed(() => props.turn.new_messages.map((message) => (message ?? {}) as { role?: unknown; content?: unknown }))
const answer = computed(() => (props.turn.response as { content?: unknown } | null)?.content)

async function save(button: HTMLElement, label: TurnLabel | null) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  const result = await press(button, () => api.labelTurn(props.turn.id, label, note.value.trim()),
    { lazy: true, done: 'Saved', loading: button.textContent ?? '' })
  busy.value = false
  if (!result) return
  if (!result.ok) {
    error.value = errorText(result.error)
    return
  }
  if (!label) note.value = ''
  emit('labelled', label, label ? note.value.trim() || null : null)
}
</script>

<template>
  <article class="turn">
    <header class="row wrap">
      <h3>{{ when(turn.at) }}</h3>
      <span class="muted">{{ turn.public_model }}</span>
      <span :class="turn.status >= 400 || turn.error ? 'error' : 'positive'">Status {{ turn.status }}</span>
    </header>
    <p v-if="turn.error" class="error">{{ turn.error }}</p>
    <p class="small muted number">
      Model reported by the provider: {{ turn.reported_model ?? 'none' }} · First token {{ millis(turn.first_ms) }} · Total {{ millis(turn.total_ms) }}
      <template v-if="usage"> · {{ usage }}</template>
    </p>
    <ol class="attempts small" aria-label="Route attempts">
      <li v-for="(attempt, index) in turn.attempts" :key="index">
        {{ providerLabel(attempt.router) }} · {{ attempt.model_id }} ·
        <span :class="attempt.outcome === 'answered' ? 'positive' : 'error'">{{ attempt.outcome.replace('_', ' ') }}</span>
        · {{ millis(attempt.ms) }}
      </li>
    </ol>
    <details v-if="turn.system || turn.tools.length" @toggle="showSetup = ($event.target as HTMLDetailsElement).open">
      <summary class="small">System prompt and tools</summary>
      <template v-if="showSetup">
        <ContentBlocks v-if="turn.system" role="system" :content="turn.system" />
        <p v-if="turn.tools.length" class="small">Tools: {{ turn.tools.join(', ') }}</p>
      </template>
    </details>
    <ContentBlocks v-for="(message, index) in messages" :key="index" :role="String(message.role ?? 'message')" :content="message.content" />
    <ContentBlocks v-if="turn.response" role="answer" :content="answer" />
    <p v-else class="small muted">No answer was recorded.</p>

    <div class="row wrap">
      <div class="row wrap" role="group" aria-label="Label this turn">
        <button v-for="[value, text] in LABELS" :key="value" class="secondary label" type="button" :disabled="busy && turn.label !== value"
          :aria-pressed="turn.label === value" @click="save($event.currentTarget as HTMLElement, turn.label === value ? null : value)">{{ text }}</button>
      </div>
      <form class="row grow note" @submit.prevent="turn.label && save(saveButton!, turn.label)">
        <input v-model="note" class="grow" maxlength="2000" aria-label="Note" :placeholder="turn.label ? 'Note (optional)' : 'Note (saved with a label)'">
        <button ref="saveButton" class="secondary" type="submit" :disabled="!turn.label || busy">Save note</button>
      </form>
    </div>
    <p v-if="error" class="field-error" role="alert">{{ error }}</p>
  </article>
</template>

<style scoped>
.turn { display: grid; gap: 10px; min-width: 0; padding: 14px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); content-visibility: auto; contain-intrinsic-size: auto 420px; }
.turn > p { overflow-wrap: anywhere; }
.attempts { margin: 0; padding-inline-start: 20px; overflow-wrap: anywhere; }
details > :not(summary) { margin-top: 8px; }
.label[aria-pressed=true] { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); }
.note { min-width: min(100%, 260px); }
input { min-width: 0; }
</style>
