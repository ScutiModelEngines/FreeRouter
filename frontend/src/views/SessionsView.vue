<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { SessionRow, TurnLabel } from '../api/api'
import { APP } from '../app.config'
import { errorText, useApi } from '../dashboard/util'
import { useProblem } from '../notifications/problems'
import { ROUTER_OPTIONS } from '../freemodels/constants'
import { byDay, clock, LABELS, turnCount } from '../sessions/format'
import RecordSettings from '../sessions/RecordSettings.vue'
import SessionView from '../sessions/SessionView.vue'
import { phoneHead } from '../shell/phone'
import PhoneHead from '../shell/PhoneHead.vue'
import Icon from '../ui/Icon.vue'
import { narrow } from '../ui/narrow'
import { remembered } from '../ui/remembered'
import SelectMenu from '../ui/SelectMenu.vue'
import { press } from '../ui/usePress'
import '../dashboard/pages.css'

const api = useApi()
const route = useRoute()
const router = useRouter()

const label = ref('')
const provider = ref('')
const rows = shallowRef<SessionRow[]>()
const next = ref<string | null>(null)
const loading = ref(false)
const error = ref('')
let controller: AbortController | undefined

const selected = computed(() => String(route.params.id ?? ''))
const blanks = remembered('sessions', 10, () => rows.value && Math.max(1, Math.min(rows.value.length, 20)))
const days = computed(() => byDay(rows.value ?? []))
const labelOptions = [{ label: 'Any label', value: '' }, ...LABELS.map(([value, text]) => ({ value, label: text }))]
const providerOptions = [{ label: 'Any provider', value: '' }, ...ROUTER_OPTIONS.map(([value, text]) => ({ value, label: text }))]

/** Hides the list on PC. Phones ignore it. */
const LIST = `${APP.key}.sessions-list`
const focused = ref(localStorage.getItem(LIST) === 'collapsed')
const detail = ref<HTMLElement>()
async function toggleList() {
  const from = detail.value!.getBoundingClientRect()
  focused.value = !focused.value
  localStorage.setItem(LIST, focused.value ? 'collapsed' : 'expanded')
  await nextTick()
  const to = detail.value!.getBoundingClientRect()
  detail.value!.animate?.([{ transform: `translate(${from.left - to.left}px, ${from.top - to.top}px)` }, { transform: 'none' }], { duration: 300, easing: 'cubic-bezier(.2, .8, .2, 1)' })
}

async function load(cursor?: string) {
  controller?.abort()
  const own = controller = new AbortController()
  loading.value = true
  if (!cursor) rows.value = undefined
  try {
    const page = await api.listSessions({ cursor, label: label.value, provider: provider.value }, own.signal)
    if (own.signal.aborted) return
    rows.value = [...(cursor ? rows.value ?? [] : []), ...page.sessions]
    next.value = page.next
    error.value = ''
  } catch (failure) {
    if (!own.signal.aborted) error.value = errorText(failure)
  } finally {
    if (controller === own) loading.value = false
  }
}
async function loadOrFail(cursor?: string) {
  await load(cursor)
  if (error.value) throw new Error(error.value)
}
const refresh = (event: MouseEvent) => press(event.currentTarget as HTMLElement, () => loadOrFail(), { lazy: true, tip: 'Refreshed' })
const more = (event: MouseEvent) => press(event.currentTarget as HTMLElement, () => loadOrFail(next.value!), { lazy: true, loading: 'Loading', done: 'Loaded' })
watch([label, provider], () => void load(), { immediate: true })
useProblem(error, async () => { await load(); return !error.value }, () => !!rows.value)
onUnmounted(() => controller?.abort())

function relabel(id: string, labels: Record<TurnLabel, number>) {
  rows.value = rows.value?.map((row) => (row.id === id ? { ...row, labels } : row))
}
function deleted(id: string) {
  rows.value = rows.value?.filter((row) => row.id !== id)
  if (selected.value === id) void router.replace('/sessions')
}
</script>

<template>
  <div class="page dash sessions-page" :class="{ open: selected, focused }">
    <h2 class="sr-only">Sessions</h2>
    <PhoneHead v-if="selected" title="Session" back="/sessions" />
    <section class="panel list" aria-label="Session list">
      <header class="panel-head">
        <h3 class="grow">Recorded sessions</h3>
        <Teleport :to="phoneHead.actions" :disabled="!narrow || !!selected || !phoneHead.actions">
          <RecordSettings />
          <button class="icon-button" type="button" aria-label="Refresh sessions" title="Refresh sessions" @click="refresh"><Icon name="refresh" /></button>
        </Teleport>
      </header>
      <div class="filters">
        <SelectMenu v-model:value="label" label="Label" :options="labelOptions" />
        <SelectMenu v-model:value="provider" label="Provider" :options="providerOptions" />
      </div>
      <div class="scroll">
        <p v-if="error && !rows && !loading" class="muted empty">Not loaded.</p>
        <template v-if="rows?.length">
          <section v-for="day in days" :key="day.title" :aria-label="day.title">
            <h4 class="small muted">{{ day.title }}</h4>
            <ul>
              <li v-for="row in day.rows" :key="row.id">
                <RouterLink :to="`/sessions/${encodeURIComponent(row.id)}`" :aria-current="row.id === selected ? 'page' : undefined">
                  <span class="row spread"><strong class="number">{{ clock(row.last_at) }}</strong><span class="small muted client">{{ row.client }}</span></span>
                  <span class="small muted">{{ row.models.join(', ') }}</span>
                  <span class="tags small">
                    <span class="tag">{{ turnCount(row.turns) }}</span>
                    <span v-if="row.errors" class="tag bad">{{ row.errors }} failed</span>
                    <template v-for="[value, text] in LABELS" :key="value">
                      <span v-if="row.labels[value]" class="tag" :class="value === 'good' ? 'good' : 'bad'">{{ text }} {{ row.labels[value] }}</span>
                    </template>
                  </span>
                </RouterLink>
              </li>
            </ul>
          </section>
        </template>
        <p v-else-if="rows" class="muted empty">{{ label || provider ? 'No sessions match these filters.' : 'No sessions yet.' }}</p>
        <div v-else-if="loading" role="status" aria-label="Loading sessions" class="skeletons">
          <h4 class="small"><span class="dash-value" /></h4>
          <ul>
            <li v-for="index in blanks" :key="index">
              <a><strong><span class="dash-value" /></strong><span class="small"><span class="dash-value wide" /></span><span class="tags small"><span class="tag"><span class="dash-value" /></span></span></a>
            </li>
          </ul>
        </div>
        <button v-if="rows && next" class="secondary more" type="button" @click="more">Load more</button>
      </div>
    </section>
    <section ref="detail" class="panel detail" aria-label="Session">
      <SessionView v-if="selected" :key="selected" :id="selected" @labels="relabel" @deleted="deleted">
        <template #lead>
          <button class="icon-button list-toggle" type="button" :aria-label="focused ? 'Show the session list' : 'Hide the session list'" :title="focused ? 'Show the list' : 'Hide the list'" @click="toggleList"><Icon name="sidebar" /></button>
        </template>
      </SessionView>
      <template v-else>
        <header class="panel-head"><button class="icon-button list-toggle" type="button" :aria-label="focused ? 'Show the session list' : 'Hide the session list'" :title="focused ? 'Show the list' : 'Hide the list'" @click="toggleList"><Icon name="sidebar" /></button></header>
        <div class="pick muted">
          <Icon name="clock" />
          <p>{{ focused ? 'Show the list to select a session.' : 'Select a session to read its conversation.' }}</p>
        </div>
      </template>
    </section>
  </div>
</template>

<style scoped>
/* The page itself never scrolls: the list and the conversation each scroll in their own panel. */
.sessions-page { flex: 1 1 0; min-height: 0; grid-template-columns: clamp(220px, 36%, 340px) minmax(0, 1fr); grid-template-rows: minmax(0, 1fr); align-content: stretch; overflow: clip; }
@media (min-width: 768px) {
  .sessions-page.focused { grid-template-columns: minmax(0, 1fr); }
  .sessions-page.focused .list { display: none; }
}
.list-toggle { margin-inline-start: var(--icon-edge); }
.panel { display: flex; flex-direction: column; min-width: 0; min-height: 0; border-radius: var(--radius); background: var(--surface); overflow: hidden; }
.panel-head { display: flex; align-items: center; gap: 4px; flex: none; min-height: 56px; padding: 8px 8px 8px var(--gutter); }
.filters { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 8px; flex: none; padding: 0 var(--gutter) 12px; border-bottom: 1px solid var(--line); }
.scroll { flex: 1; min-height: 0; overflow-y: auto; scrollbar-gutter: stable; padding: 0 calc(var(--gutter) - 10px - var(--sb)) 8px calc(var(--gutter) - 10px); }
h4 { position: sticky; top: 0; z-index: 1; margin: 0; padding: 12px 10px 6px; background: var(--surface); font-weight: 600; }
ul { display: grid; gap: 2px; margin: 0; padding: 0; list-style: none; }
ul a { display: grid; gap: 4px; padding: 10px; color: var(--text); text-decoration: none; overflow-wrap: anywhere; transition: background-color .12s; }
ul a:hover { background: var(--hover); }
ul a:active { background: var(--pressed-bg); }
ul a:focus-visible { outline-offset: -2px; }
ul a[aria-current=page] { background: var(--accent-soft); }
.client { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tags { display: flex; flex-wrap: wrap; gap: 4px; margin-block-start: 2px; }
.tag { padding: 0 7px; border-radius: var(--radius); background: var(--hover); color: var(--muted); }
.tag.good { color: var(--positive); }
.tag.bad { color: var(--error); }
.empty { padding: 14px 10px; }
.more { width: 100%; margin-block-start: 8px; }
.skeletons { pointer-events: none; }
.pick { flex: 1; display: grid; place-content: center; justify-items: center; gap: 10px; padding: 24px; text-align: center; }
.pick .icon { width: 28px; height: 28px; }
@media (max-width: 767px) {
  .sessions-page { grid-template-columns: minmax(0, 1fr); padding: 0; }
  .sessions-page:not(.open) .detail, .sessions-page.open .list, .list-toggle { display: none; }
  .panel { border: 0; border-radius: 0; background: none; }
  .panel-head { display: none; }
  .filters { padding: 8px var(--gutter) 16px; }
  h4 { background: var(--bg); }
  ul a { gap: 6px; min-height: 64px; padding-block: 14px; }
}
/* Too short for a fixed head: the whole panel scrolls. */
@media (max-height: 480px) {
  .panel { overflow-y: auto; scrollbar-gutter: stable; }
  .scroll { flex: none; overflow: visible; }
}
</style>
