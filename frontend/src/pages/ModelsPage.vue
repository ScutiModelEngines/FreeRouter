<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { transportKey } from '../api/api'
import EvidenceForm from '../freemodels/EvidenceForm.vue'
import NamedModels from '../freemodels/NamedModels.vue'
import RoutingDialog from '../freemodels/RoutingDialog.vue'
import SmartTiers from '../freemodels/SmartTiers.vue'
import { routerLabel, sourceText } from '../freemodels/constants'
import { useStatus } from '../freemodels/useStatus'
import { statusTotals } from '../lib/freemodels-ui'
import Icon from '../ui/Icon.vue'
import { press } from '../ui/usePress'

const api = inject(transportKey)!
const { data, error, loading, load, reload } = useStatus(api)
void load()

const dialog = ref<InstanceType<typeof RoutingDialog>>()
const tiers = computed(() => data.value?.tiers ?? [])
const named = computed(() => data.value?.named_models ?? [])
const totals = computed(() => statusTotals(tiers.value, named.value))
const expired = computed(() => data.value?.expired_assignments ?? 0)
const metrics = computed(() => [
  { label: 'Smart tiers ready', value: `${totals.value.ready} / ${totals.value.tiers}`, caption: 'Available for Smart routing' },
  { label: 'Active tier routes', value: totals.value.routes, caption: 'Qualified routes outside cooldown' },
  { label: 'Pinned models ready', value: `${totals.value.pinnedReady} / ${totals.value.pinned}`, caption: 'Available in your model picker' },
])
const badge = computed(() => {
  if (!data.value) return error.value ? 'Status unavailable' : 'Loading…'
  return tiers.value.length ? `${totals.value.ready} of ${totals.value.tiers} tiers ready` : 'No tier status'
})

function refresh(event: Event) {
  void press(event.currentTarget as HTMLElement, () => reload(), { lazy: true, tip: 'Refreshed' })
}
</script>

<template>
  <div class="page freemodels-card freemodels-status">
    <div class="status-intro">
      <div>
        <h2>Models</h2>
        <p class="small muted">Review available Smart tiers and manage named models.</p>
      </div>
      <div class="row">
        <span class="connections-badge small" :data-ready="data && totals.ready ? '' : undefined" role="status">{{ badge }}</span>
        <button type="button" class="icon-button" aria-label="Refresh status" title="Refresh status" @click="refresh"><Icon name="retry" /></button>
      </div>
    </div>

    <p v-if="error" class="small error" role="alert">{{ error }}</p>
    <p v-else-if="expired > 0" class="small error" role="status">
      {{ expired }} tier assignment{{ expired === 1 ? '' : 's' }} expired.
      Give those routes a tier again under “Add route evidence” below to use them.
    </p>

    <div class="status-metrics">
      <div v-for="metric in metrics" :key="metric.label" class="status-metric">
        <span class="status-caption">{{ metric.label }}</span>
        <strong>{{ data ? metric.value : '—' }}</strong>
        <span class="status-caption">{{ metric.caption }}</span>
      </div>
    </div>

    <SmartTiers :tiers="tiers" :loaded="!!data" :loading="loading" @open="dialog?.open($event, 'tier')" />
    <NamedModels :models="named" :loaded="!!data" :loading="loading" @open="dialog?.open($event, 'named')" @changed="load()" />

    <section class="connections-section status-block">
      <h3>Sources</h3>
      <p class="status-caption">Routes found per provider. Manage them on <RouterLink to="/connections">Connections</RouterLink>.</p>
      <ul v-if="data?.sources.length" class="sources">
        <li v-for="source in data.sources" :key="source.router" class="freemodels-result">
          <strong>{{ routerLabel(source.router) }}</strong>
          <span class="small muted">{{ sourceText(source) }}</span>
        </li>
      </ul>
      <p v-else-if="data" class="small muted">No provider reported routes.</p>
    </section>

    <details class="freemodels-disclosure">
      <summary>Add route evidence (optional)</summary>
      <EvidenceForm @saved="load()" />
    </details>

    <RoutingDialog ref="dialog" :tiers="tiers" :named="named" :strategy="data?.strategy ?? []" :named-strategy="data?.named_strategy ?? []" />
  </div>
</template>

<style scoped>
/* .page is a grid with its own gap, so the panel's block margins would double it. */
.page > .status-intro, .page > .status-metrics, .page > :deep(.named-grid) { margin: 0; }
.page :deep(.status-block > h3) { font-size: 16px; }
.sources { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 8px; margin: 0; padding: 0; list-style: none; }
</style>
