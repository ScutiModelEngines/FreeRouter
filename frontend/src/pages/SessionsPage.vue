<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { SessionRow, TurnLabel } from '../api/api'
import { errorText, providerLabel, useApi, when } from '../dashboard/util'
import { ROUTER_OPTIONS } from '../freemodels/constants'
import { LABELS } from '../sessions/format'
import RecordSettings from '../sessions/RecordSettings.vue'
import SessionView from '../sessions/SessionView.vue'
import Icon from '../ui/Icon.vue'
import SelectMenu from '../ui/SelectMenu.vue'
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
const detail = ref<HTMLElement>()
let controller: AbortController | undefined

const selected = computed(() => String(route.params.id ?? ''))
const labelOptions = [{ label: 'Any label', value: '' }, ...LABELS.map(([value, text]) => ({ value, label: text }))]
const providerOptions = [{ label: 'Any provider', value: '' }, ...ROUTER_OPTIONS.map(([value, text]) => ({ value, label: text }))]

async function load(cursor?: string) {
  controller?.abort()
  const own = controller = new AbortController()
  loading.value = true
  error.value = ''
  if (!cursor) rows.value = undefined
  try {
    const page = await api.listSessions({ cursor, label: label.value, provider: provider.value }, own.signal)
    if (own.signal.aborted) return
    rows.value = [...(cursor ? rows.value ?? [] : []), ...page.sessions]
    next.value = page.next
  } catch (failure) {
    if (!own.signal.aborted) error.value = errorText(failure)
  } finally {
    if (controller === own) loading.value = false
  }
}
watch([label, provider], () => void load(), { immediate: true })
onUnmounted(() => controller?.abort())

// A row far down the list opens its session at the top, not above the view.
watch(selected, async (id) => {
  await nextTick()
  if (id && detail.value && detail.value.getBoundingClientRect().top < 0) detail.value.scrollIntoView()
})

function relabel(id: string, labels: Record<TurnLabel, number>) {
  rows.value = rows.value?.map((row) => (row.id === id ? { ...row, labels } : row))
}
function deleted(id: string) {
  rows.value = rows.value?.filter((row) => row.id !== id)
  if (selected.value === id) void router.replace('/sessions')
}

const labelText = (row: SessionRow) => LABELS.filter(([value]) => row.labels[value])
  .map(([value, text]) => `${text} ${row.labels[value]}`).join(' · ')
</script>

<template>
  <div class="page dash">
    <h2>Sessions</h2>
    <RecordSettings />
    <div class="split" :class="{ open: selected }">
      <section class="list" aria-label="Session list">
        <div class="row wrap">
          <SelectMenu v-model:value="label" label="Label" :options="labelOptions" />
          <SelectMenu v-model:value="provider" label="Provider" :options="providerOptions" />
          <span class="grow" />
          <button class="icon-button" type="button" aria-label="Refresh sessions" title="Refresh sessions" :aria-busy="loading" @click="load()">
            <span v-if="loading" class="spinner" /><Icon v-else name="refresh" />
          </button>
        </div>
        <p v-if="error" class="dash-notice" role="alert">{{ error }} <button class="secondary" type="button" @click="load()">Retry</button></p>
        <ul v-if="rows?.length">
          <li v-for="row in rows" :key="row.id">
            <RouterLink :to="`/sessions/${encodeURIComponent(row.id)}`" :aria-current="row.id === selected ? 'page' : undefined">
              <span class="row spread"><strong>{{ when(row.last_at) }}</strong><span class="small muted">{{ row.client }}</span></span>
              <span class="small muted">{{ row.turns }} turns<span v-if="row.errors" class="error"> · {{ row.errors }} failed</span> · {{ row.models.join(', ') }}</span>
              <span v-if="labelText(row)" class="small">{{ labelText(row) }}</span>
            </RouterLink>
          </li>
        </ul>
        <p v-else-if="rows" class="muted">{{ label || provider ? `No sessions match these filters.` : 'No sessions yet.' }}</p>
        <div v-else-if="loading" role="status" aria-label="Loading sessions" class="skeletons">
          <div v-for="index in 4" :key="index" class="skeleton" />
        </div>
        <button v-if="rows && next" class="secondary" type="button" :aria-busy="loading" :disabled="loading" @click="load(next)">
          {{ loading ? 'Loading…' : 'Load more' }}
        </button>
      </section>
      <section ref="detail" class="detail" aria-label="Session">
        <template v-if="selected">
          <RouterLink to="/sessions" class="back">Back to the list</RouterLink>
          <SessionView :key="selected" :id="selected" @labels="relabel" @deleted="deleted" />
        </template>
        <p v-else class="muted">Select a session to see its turns{{ provider ? ` (filtered to ${providerLabel(provider)})` : '' }}.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.split { display: grid; grid-template-columns: minmax(320px, 1fr) minmax(0, 2.4fr); gap: 16px; align-items: start; }
.list { position: sticky; top: 0; display: grid; gap: 8px; align-content: start; min-width: 0; max-height: calc(var(--view-height) - 90px); overflow-y: auto; scrollbar-gutter: stable; padding: 2px; }
.detail { display: grid; gap: 12px; align-content: start; min-width: 0; }
ul { display: grid; gap: 4px; margin: 0; padding: 0; list-style: none; }
ul a { display: grid; gap: 2px; padding: 10px 12px; color: var(--text); text-decoration: none; overflow-wrap: anywhere; background: var(--panel); border-left: 2px solid transparent; }
ul a:hover { background: var(--hover); }
ul a[aria-current=page] { background: var(--accent-soft); border-left-color: var(--accent); }
.skeletons { display: grid; gap: 4px; }
.skeleton { height: 62px; border-radius: var(--radius); background: var(--panel); animation: pulse 1.2s ease-in-out infinite alternate; }
@keyframes pulse { to { opacity: .45; } }
.back { display: none; }
@media (max-width: 899px) {
  .split { grid-template-columns: minmax(0, 1fr); }
  .list { position: static; max-height: none; }
  .split:not(.open) .detail, .split.open .list { display: none; }
  .back { display: inline-block; justify-self: start; padding: 8px 0; }
}
</style>
