<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import { transportKey } from '../api/api'
import type { FreeModels, RouteCandidate } from '../api/api'
import { routeMatches } from '../lib/freemodels-ui'
import Icon from '../ui/Icon.vue'
import PageNav from '../ui/PageNav.vue'
import { remembered } from '../ui/remembered'
import { usePages } from '../ui/usePages'
import { press } from '../ui/usePress'
import { errorText } from '../dashboard/util'
import { ROUTER_OPTIONS, routerLabel, routesKey, usableCandidates, type SelectedRoute } from './constants'

const props = defineProps<{
  data: FreeModels | null
  loading: boolean
  selected: Map<string, SelectedRoute>
  off: Set<string>
  reload: () => Promise<void>
}>()
const emit = defineEmits<{ changed: [] }>()

const api = inject(transportKey)!
const filter = ref('')
const error = ref('')
const fetchButton = ref<HTMLButtonElement>()

const candidates = computed(() => usableCandidates(props.data))
const visible = computed(() => candidates.value.filter((row) => !props.off.has(row.router) && routeMatches(row, filter.value)))
const PAGE_SIZE = 50
const { page, offset } = usePages(() => visible.value.length, PAGE_SIZE)
const list = ref<HTMLElement>()
watch(() => [filter.value, ...props.off].join(), () => { page.value = 0 })
watch(page, () => { if (list.value) list.value.scrollTop = 0 })
const waiting = computed(() => !candidates.value.length && props.loading)
const last = remembered('bench-routes', PAGE_SIZE, () => candidates.value.length || undefined)
const providers = computed(() => waiting.value ? ROUTER_OPTIONS.map(([router, label]) => ({ router, label, count: '…', hint: undefined })) : ROUTER_OPTIONS
  .map(([router, label]) => {
    const own = candidates.value.filter((row) => row.router === router)
    const disabled = own.filter((row) => row.available === false).length
    return { router, label, count: own.length, hint: `${own.length - disabled} enabled, ${disabled} disabled` }
  })
  .filter((row) => row.count))
const countText = computed(() => candidates.value.length
  ? `${visible.value.length} of ${candidates.value.length} routes · ${props.selected.size} selected` : waiting.value ? 'Loading routes…' : '')

function detail(row: RouteCandidate): string {
  const pricing = ({ paid: 'paid', assumed: 'assumed free, may incur charges' } as Record<string, string>)[row.pricing ?? '']
    ?? (row.free_verified ? 'free verified' : 'pricing unverified')
  return [
    row.available === false ? 'disabled' : '',
    row.tier ? row.tier + ' tier' : 'no tier',
    pricing,
    row.smart_eligible ? 'in Smart' : 'not in Smart',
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
  if (!props.off.delete(router)) {
    props.off.add(router)
    for (const [key, route] of [...props.selected]) if (route.router === router) props.selected.delete(key)
  }
  emit('changed')
}

function clearSelected() {
  props.selected.clear()
  emit('changed')
}

async function fetchCatalog() {
  error.value = ''
  const result = await press(fetchButton.value!, () => props.reload(), { lazy: true, tip: 'Catalog fetched' })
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
    <legend class="sr-only">Routes</legend>
    <div v-if="providers.length" class="freemodels-providers" role="group" aria-label="Providers to benchmark">
      <button v-for="row in providers" :key="row.router" type="button" class="freemodels-provider-toggle"
        :aria-pressed="!off.has(row.router)" :title="row.hint"
        @click="toggleProvider(row.router)">{{ row.label }} ({{ row.count }})</button>
    </div>
    <div class="freemodels-filter">
      <input v-model="filter" name="route_filter" type="search" placeholder="Search model, router or provider"
        aria-label="Filter routes" autocomplete="off" spellcheck="false" />
      <button ref="fetchButton" type="button" class="icon-button" aria-label="Fetch catalog" title="Fetch catalog" @click="fetchCatalog"><Icon name="refresh" /></button>
    </div>
    <div class="freemodels-route-notes small muted">
      <span class="freemodels-route-count">
        <span role="status">{{ countText }}</span>
        <button v-if="selected.size" type="button" class="icon-button" aria-label="Clear selected routes" title="Clear selected routes" @click="clearSelected"><Icon name="close" /></button>
      </span>
      <span>Select none to use every route of the chosen providers.</span>
    </div>
    <p class="small error" role="alert" :hidden="!error">{{ error }}</p>
    <div v-if="waiting" class="freemodels-route-list" aria-hidden="true"><span v-for="n in Math.min(last, PAGE_SIZE)" :key="n" class="freemodels-route blank" /></div>
    <p v-else-if="!candidates.length" class="small muted">No routes discovered yet. Set up a provider on <RouterLink to="/connections">Connections</RouterLink>, then fetch the catalog.</p>
    <p v-else-if="!visible.length" class="small muted">{{ filter.trim() ? 'No routes match this search.' : 'Every provider is off.' }}</p>
    <div v-else ref="list" class="freemodels-route-list">
      <div v-for="row in visible.slice(offset, offset + PAGE_SIZE)" :key="routesKey(row)" class="freemodels-route-card">
        <label class="freemodels-route" :title="`${row.model_id}\n${routerLabel(row.router)} · upstream ${row.upstream_id}\n${detail(row)}`">
          <input type="checkbox" :checked="selected.has(routesKey(row))" @change="toggleRoute(row, $event)" />
          <span class="freemodels-route-text">
            <strong>{{ row.model_id }}</strong>
            <span class="small muted">{{ routerLabel(row.router) }} · {{ row.upstream_id }}</span>
            <span class="small muted">{{ detail(row) }}</span>
          </span>
        </label>
        <button v-if="row.available === false && row.router === 'freellmapi'" type="button" class="icon-button"
          :disabled="!data?.admin_login" :aria-label="`Enable ${row.model_id} in FreeLLMAPI`"
          :title="data?.admin_login ? 'Enable in FreeLLMAPI' : 'Save the FreeLLMAPI dashboard login on Connections first'" @click="enable(row, $event)">
          <Icon name="plus" />
        </button>
      </div>
    </div>
    <PageNav v-model:page="page" :total="waiting ? last : visible.length" :size="PAGE_SIZE" />
  </fieldset>
</template>

<style scoped>
.blank { pointer-events: none; animation: freemodels-pulse 1.2s ease-in-out infinite; }
</style>
