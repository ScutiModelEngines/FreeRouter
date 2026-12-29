<script setup lang="ts">
import { computed, inject, ref, useId, watch } from 'vue'
import { transportKey } from '../api/api'
import type { FreeModel, Movable, RouteCandidate } from '../api/api'
import { routingDetails } from '../lib/freemodels-ui'
import AppDialog from '../ui/AppDialog.vue'
import Icon from '../ui/Icon.vue'
import CatalogRoutes from './CatalogRoutes.vue'
import { routerLabel, tierLabel } from './constants'
import ModelTierField from './ModelTierField.vue'
import MoveRouteDialog from './MoveRouteDialog.vue'
import { useRouteTests } from './useRouteTests'

const props = defineProps<{ tiers: FreeModel[]; named: FreeModel[]; strategy: string[]; namedStrategy: string[]
  /** Loads the models again after a change; without it the dialog is read-only. */ reload?: () => Promise<void> }>()

const titleId = useId()
const shown = ref(false)
const choice = ref<FreeModel | null>(null)
const kind = ref<'tier' | 'named'>('tier')
const body = ref<HTMLDivElement>()
const strategyDetails = ref<HTMLDetailsElement>()

const strategyLines = computed(() => kind.value === 'tier'
  ? props.strategy : [...(choice.value?.strategy ?? []), ...props.namedStrategy])
const details = computed(() => routingDetails((kind.value === 'tier' ? choice.value?.routes : choice.value?.smart_routes) ?? []))
const groups = computed(() => [
  { title: 'Active routes', description: 'Tried in priority order. Highest priority first.', routes: details.value.active, cooling: false },
  ...(details.value.cooling.length
    ? [{ title: 'Cooling down', description: 'Temporarily skipped by Smart routing.', routes: details.value.cooling, cooling: true }] : []),
])

const api = inject(transportKey)!
const routeTests = useRouteTests(api, async () => { await props.reload?.() })
const moving = ref(false)
const what = ref<Movable | null>(null)
const error = ref('')

async function move(target: Movable, to: string | null) {
  await api.moveFreeModels(target, to)
  await props.reload!()
}

async function setTier(id: string, tier: string | null) {
  await api.putFreeModelsTier(id, tier)
  await props.reload!()
}

async function stop({ router, model_id, upstream_id }: RouteCandidate, stopped: boolean) {
  await api.stopFreeModelsRoute({ router, model_id, upstream_id: upstream_id! }, stopped)
  await props.reload!()
}

function choose(target: Movable) {
  what.value = target
  error.value = ''
  moving.value = true
}

watch([() => props.tiers, () => props.named], () => {
  const list = kind.value === 'tier' ? props.tiers : props.named
  const updated = list.find((item) => item.id === choice.value?.id)
  if (updated) choice.value = updated
  else if (kind.value === 'named') shown.value = false // its last route moved away
})

function latencyText(ms?: number | null): string {
  if (ms == null) return '—'
  return ms >= 1000 ? `${(ms / 1000).toFixed(ms >= 10000 ? 0 : 1)} s` : `${Math.round(ms)} ms`
}

function coolingText(route: RouteCandidate): string {
  return `Cooling down${route.cooldown_until ? ` until ${new Date(route.cooldown_until * 1000).toLocaleString()}` : ''}`
}

function open(next: FreeModel, nextKind: 'tier' | 'named') {
  choice.value = next
  kind.value = nextKind
  routeTests.clear()
  error.value = ''
  if (strategyDetails.value) strategyDetails.value.open = false
  shown.value = true
  requestAnimationFrame(() => { if (body.value) body.value.scrollTop = 0 })
}

defineExpose({ open })
</script>

<template>
  <AppDialog v-model:open="shown" class="freemodels-routing-dialog" data-size="large" :labelledby="titleId">
    <div class="routing-head">
      <div>
        <h2 :id="titleId">{{ choice ? tierLabel(choice) : '' }} routing</h2>
        <p class="routing-description">{{ kind === 'tier' ? 'Smart tier' : 'Named model' }} · Route selection and performance</p>
      </div>
      <button type="button" class="icon-button" aria-label="Close" title="Close" @click="shown = false"><Icon name="close" /></button>
    </div>
    <div ref="body" class="freemodels-routing-body">
      <div class="routing-metrics">
        <div class="routing-metric"><span class="routing-label">Active routes</span><strong>{{ details.active.length }}</strong></div>
        <div class="routing-metric"><span class="routing-label">Verified free</span><strong>{{ details.verified }}</strong></div>
        <div class="routing-metric"><span class="routing-label">Cooling down</span><strong>{{ details.cooling.length }}</strong></div>
      </div>
      <ModelTierField v-if="kind === 'named' && choice && reload" :choice="choice" :save="setTier" />
      <section v-for="group in groups" :key="group.title" class="routing-section">
        <div><h3>{{ group.title }}</h3><p class="routing-description">{{ group.description }}</p></div>
        <ol v-if="group.routes.length" class="routing-routes" role="list">
          <li v-for="(route, index) in group.routes" :key="index" class="routing-route" :class="{ 'routing-cooling': group.cooling }">
            <span v-if="!group.cooling" class="routing-rank">{{ index + 1 }}</span>
            <div class="routing-route-name"><span class="routing-label">{{ routerLabel(route.router) }}</span><strong>{{ route.model_id }}</strong></div>
            <span class="routing-price" :class="{ assumed: route.assumed }">{{ route.pricing === 'paid' ? 'Paid' : route.assumed ? 'Unknown price' : 'Free verified' }}</span>
            <div class="routing-value">
              <span class="routing-label">Recent success</span>
              <strong>{{ route.recent_success_rate == null ? '—' : Math.round(route.recent_success_rate * 100) + '%' }}</strong>
            </div>
            <div class="routing-value"><span class="routing-label">Median latency</span><strong>{{ latencyText(route.median_latency_ms) }}</strong></div>
            <span v-if="group.cooling" class="routing-cooldown">{{ coolingText(route) }}</span>
          </li>
        </ol>
        <p v-else class="routing-description">No active Smart-qualified routes for this {{ kind === 'tier' ? 'tier' : 'named model' }} right now.</p>
      </section>
      <p v-if="error" class="small error" role="alert">{{ error }}</p>
      <CatalogRoutes v-if="kind === 'named' && choice" :choice="choice" :move="reload && move" :tests="reload && routeTests" :stop="reload && stop" @choose="choose" @failed="error = $event" />
      <details v-if="strategyLines.length" ref="strategyDetails" class="routing-strategy">
        <summary>
          Routing strategy
          <span class="small muted">{{ strategyLines.length }} rule{{ strategyLines.length === 1 ? '' : 's' }}</span>
        </summary>
        <ul><li v-for="(line, index) in strategyLines" :key="index">{{ line }}</li></ul>
      </details>
    </div>
    <div class="dialog-actions">
      <p class="routing-description">Smart routing skips cooled or unavailable routes.</p>
      <span class="connections-badge routing-ready small" :data-ready="choice?.available ? '' : undefined">{{ choice?.available ? 'Ready' : 'Unavailable' }}</span>
    </div>
  </AppDialog>
  <MoveRouteDialog v-if="reload" v-model:open="moving" :what="what" :from="choice" :models="named" :move="move" />
</template>
