<script setup lang="ts">
import { computed, ref } from 'vue'
import type { SessionTurn, TurnLabel } from '../api/api'
import { errorText, millis, providerLabel, useApi, when } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import { press } from '../ui/usePress'
import ContentBlocks from './ContentBlocks.vue'
import { LABELS } from './format'

const props = defineProps<{ turn: SessionTurn }>()
const emit = defineEmits<{ labelled: [label: TurnLabel | null, note: string | null] }>()

const api = useApi()
const note = ref(props.turn.note ?? '')
const error = ref('')
const busy = ref(false)
const failed = props.turn.status >= 400 || !!props.turn.error
const showDetails = ref(failed)
const saveButton = ref<HTMLButtonElement>()

const last = computed(() => props.turn.attempts.slice(-1)[0])
const usage = computed(() => Object.entries(props.turn.usage ?? {})
  .filter(([, value]) => typeof value === 'number').map(([name, value]) => `${name.replace(/_/g, ' ')} ${value}`).join(' · '))
const messages = computed(() => props.turn.new_messages.map((message) => (message ?? {}) as { role?: unknown; content?: unknown }))
const answer = computed(() => (props.turn.response as { content?: unknown } | null)?.content)

async function save(button: HTMLElement, label: TurnLabel | null) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  const icon = button.classList.contains('icon-button')
  const result = await press(button, () => api.labelTurn(props.turn.id, label, note.value.trim()),
    icon ? { lazy: true, tip: 'Saved' } : { lazy: true, done: 'Saved', loading: button.textContent ?? '' })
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
    <header class="row wrap small muted number">
      <span class="dot" :class="failed ? 'fail' : 'ok'" />
      <h3>{{ when(turn.at) }}</h3>
      <span :class="{ error: failed }">{{ failed ? `Failed, status ${turn.status}` : 'Answered' }}</span>
      <span v-if="last">{{ providerLabel(last.router) }} · {{ last.model_id }}</span>
      <span>{{ millis(turn.total_ms) }}</span>
      <span v-if="turn.attempts.length > 1">{{ turn.attempts.length }} attempts</span>
    </header>
    <p v-if="turn.error" class="failure error">{{ turn.error }}</p>

    <ContentBlocks v-for="(message, index) in messages" :key="index" :role="String(message.role ?? 'message')" :content="message.content" />
    <ContentBlocks v-if="turn.response" role="answer" :content="answer" />
    <p v-else class="small muted">No answer was recorded.</p>

    <details class="small" :open="failed" @toggle="showDetails = ($event.target as HTMLDetailsElement).open">
      <summary>Request details</summary>
      <div v-if="showDetails" class="details">
        <dl class="dash-facts">
          <dt>Model asked for</dt><dd>{{ turn.public_model }}</dd>
          <dt>Model reported by the provider</dt><dd>{{ turn.reported_model ?? 'None' }}</dd>
          <dt>First token</dt><dd>{{ millis(turn.first_ms) }}</dd>
          <template v-if="usage"><dt>Usage</dt><dd>{{ usage }}</dd></template>
          <template v-if="turn.tools.length"><dt>Tools</dt><dd>{{ turn.tools.join(', ') }}</dd></template>
        </dl>
        <h4>Route attempts</h4>
        <ol>
          <li v-for="(attempt, index) in turn.attempts" :key="index">
            {{ providerLabel(attempt.router) }} · {{ attempt.model_id }} ·
            <span :class="{ answered: 'positive', superseded: 'muted' }[attempt.outcome] ?? 'error'">{{ attempt.outcome === 'superseded' ? 'not needed, another route was faster' : attempt.outcome.replace('_', ' ') }}</span>
            · {{ millis(attempt.ms) }}
          </li>
        </ol>
        <template v-if="turn.system">
          <h4>System prompt</h4>
          <ContentBlocks role="system" :content="turn.system" />
        </template>
      </div>
    </details>

    <div class="row wrap">
      <div class="labels" role="group" aria-label="Label this turn">
        <button v-for="[value, text] in LABELS" :key="value" type="button" :disabled="busy && turn.label !== value"
          :aria-pressed="turn.label === value" @click="save($event.currentTarget as HTMLElement, turn.label === value ? null : value)">{{ text }}</button>
      </div>
      <form class="note" @submit.prevent="turn.label && save(saveButton!, turn.label)">
        <input v-model="note" maxlength="2000" aria-label="Note" :disabled="!turn.label" :placeholder="turn.label ? 'Note (optional)' : 'Pick a label to add a note'">
        <button ref="saveButton" class="icon-button" type="submit" aria-label="Save note" title="Save note" :disabled="!turn.label || busy"><Icon name="check" /></button>
      </form>
    </div>
    <p v-if="error" class="field-error" role="alert">{{ error }}</p>
  </article>
</template>

<style scoped>
.turn { display: grid; gap: 12px; min-width: 0; padding-block: 18px; content-visibility: auto; contain-intrinsic-size: auto 320px; }
.turn + .turn { border-top: 1px solid var(--line); }
.turn > p { overflow-wrap: anywhere; }
header { gap: 4px 10px; overflow-wrap: anywhere; }
header h3 { color: var(--text); font-size: 13px; }
.failure { padding: 8px 12px; border-radius: var(--radius); background: color-mix(in srgb, var(--error) 12%, transparent); }
summary { min-height: 34px; padding: 0 12px; color: var(--muted); }
.details { display: grid; gap: 10px; }
.dash-facts dd { text-align: start; }
h4 { margin: 0; font-size: 12px; }
ol { margin: 0; padding-inline-start: 20px; overflow-wrap: anywhere; }
.labels { display: flex; gap: 2px; padding: 2px; border-radius: var(--radius); background: var(--hover); }
.labels button { min-height: 28px; padding: 2px 12px; color: var(--muted); }
.labels button[aria-pressed=true] { background: var(--accent-soft); color: var(--accent); }
.note { position: relative; flex: 1; min-width: min(100%, 220px); }
.note input { width: 100%; min-height: 34px; padding-inline-end: 38px; }
.note .icon-button { position: absolute; inset-block-start: calc(50% - 14px); inset-inline-end: 4px; width: 28px; height: 28px; }
.note .icon-button::after { content: ""; position: absolute; inset: -8px; }
@media (max-width: 767px) { .labels { flex: 1 0 auto; } .labels button { flex: 1; min-height: 40px; } .note input { min-height: 44px; } }
</style>
