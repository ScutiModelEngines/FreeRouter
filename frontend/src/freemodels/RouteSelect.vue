<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { transportKey } from '../api/api'
import type { FreeModels, RouteCandidate } from '../api/api'
import { routeMatches } from '../lib/freemodels-ui'
import Icon from '../ui/Icon.vue'
import { press } from '../ui/usePress'
import { errorText, ROUTER_OPTIONS, routerLabel, routesKey, sourceText, usableCandidates, type SelectedRoute } from './constants'

const props = defineProps<{
  data: FreeModels | null
  selected: Map<string, SelectedRoute>
  off: Set<string>
  reload: (includeDisabled?: boolean) => Promise<void>
}>()
const emit = defineEmits<{ changed: [] }>()

const api = inject(transportKey)!
const filter = ref('')
const includeDisabled = ref(false)
const error = ref('')
const fetchButton = ref<HTMLButtonElement>()
const fetchLabel = ref<HTMLSpanElement>()

const candidates = computed(() => usableCandidates(props.data))
const visible = computed(() => candidates.value.filter((row) => routeMatches(row, filter.value)))
const providers = computed(() => ROUTER_OPTIONS
  .map(([router, label]) => ({ router, label, count: candidates.value.filter((row) => row.router === router).length }))
  .filter((row) => row.count))
const countText = computed(() => candidates.value.length
  ? `${visible.value.length} of ${candidates.value.length} routes · ${props.selected.size} selected` : '')
const sourceLine = computed(() => (props.data?.sources ?? [])
  .map((source) => `${routerLabel(source.router)}: ${sourceText(source)}`).join(' · '))
const needsLogin = computed(() => !props.data?.admin_login
  && candidates.value.some((row) => row.router === 'freellmapi' && row.available === false))

function detail(row: RouteCandidate): string {
  const pricing = ({ paid: 'paid', assumed: 'assumed free — may incur charges' } as Record<string, string>)[row.pricing ?? '']
    ?? (row.free_verified ? 'free verified' : 'pricing unverified')
  return [
    row.available === false ? 'disabled in router' : '',
    row.upstream_id ? 'upstream ' + row.upstream_id : 'upstream unavailable',
    row.tier ? 'tier ' + row.tier : 'no tier',
    pricing,
    row.smart_eligible ? 'smart eligible' : 'not smart eligible',
  ].filter(Boolean).join(' · ')
}

function toggleRoute(row: RouteCandidate, event: Event) {
  const key = routesKey(row)
  if ((event.target as HTMLInputElement).checked) {
    props.selected.set(key, { router: row.router, model_id: row.model_id, upstream_id: row.upstream_id })
  } else props.selected.delete(key)
  emit('changed')
}

function toggleProvider(router: string) {
  if (!props.off.delete(router)) props.off.add(router)
  emit('changed')
}

async function fetchCatalog() {
  error.value = ''
  const result = await press(fetchButton.value!, () => props.reload(includeDisabled.value),
    { lazy: true, loading: 'Fetching', done: 'Fetched', label: fetchLabel.value })
  if (result && !result.ok) error.value = errorText(result.error)
}

async function enable(row: RouteCandidate, event: Event) {
  error.value = ''
  const result = await press(event.currentTarget as HTMLElement,
    () => api.enableFreeModelsRoute(row.router, row.model_id), { lazy: true, tip: 'Enabled' })
  if (!result) return
  if (!result.ok) error.value = errorText(result.error) || 'Could not enable the route.'
  else await props.reload().catch((failure) => { error.value = errorText(failure) })
}
</script>

<template>
  <fieldset class="freemodels-routes">
    <legend>Routes</legend>
    <div class="connections-actions row wrap">
      <button ref="fetchButton" type="button" class="connections-button secondary" @click="fetchCatalog"><span ref="fetchLabel">Fetch catalog</span></button>
      <label class="freemodels-route grow">
        <input v-model="includeDisabled" type="checkbox" @change="reload(includeDisabled).catch(() => {})" />
        <span class="freemodels-route-text">Include disabled routes (listed only; enable them in their service to test)</span>
      </label>
    </div>
    <p v-if="needsLogin" class="small muted">To enable a disabled FreeLLMAPI route here, save the dashboard login on <RouterLink to="/connections">Connections</RouterLink>.</p>
    <p class="small error result-note" role="alert" :hidden="!error">{{ error }}</p>
    <p class="freemodels-source-line small muted" role="status">{{ sourceLine }}</p>
    <div v-if="providers.length > 1" class="freemodels-providers" role="group" aria-label="Providers to benchmark">
      <button v-for="row in providers" :key="row.router" type="button" class="freemodels-provider-toggle"
        :aria-pressed="!off.has(row.router)" @click="toggleProvider(row.router)">{{ row.label }} ({{ row.count }})</button>
    </div>
    <div class="freemodels-filter">
      <input v-model="filter" name="route_filter" type="search" placeholder="Search model, router or provider"
        aria-label="Filter routes" autocomplete="off" spellcheck="false" />
      <span class="freemodels-route-count small muted">{{ countText }}</span>
    </div>
    <div class="freemodels-route-list">
      <p v-if="!candidates.length" class="small muted">No routes discovered yet. Set up a provider on <RouterLink to="/connections">Connections</RouterLink>, then fetch the catalog.</p>
      <p v-else-if="!visible.length" class="small muted">No routes match this filter.</p>
      <div v-for="row in visible" :key="routesKey(row)" class="row">
        <label class="freemodels-route grow">
          <input type="checkbox" :disabled="!row.upstream_id || row.available === false"
            :checked="selected.has(routesKey(row))" @change="toggleRoute(row, $event)" />
          <span class="freemodels-route-text">
            <strong>{{ routerLabel(row.router) + ' · ' + row.model_id }}</strong>
            <span class="small muted">{{ detail(row) }}</span>
          </span>
        </label>
        <button v-if="row.available === false && row.router === 'freellmapi'" type="button" class="icon-button"
          :disabled="!data?.admin_login" :aria-label="`Enable ${row.model_id} in FreeLLMAPI`"
          :title="data?.admin_login ? 'Enable in FreeLLMAPI' : 'Save the FreeLLMAPI dashboard login first'" @click="enable(row, $event)">
          <Icon name="plus" />
        </button>
      </div>
    </div>
  </fieldset>
</template>
