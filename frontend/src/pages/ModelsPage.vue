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
import MenuPopover from '../ui/MenuPopover.vue'
import { press } from '../ui/usePress'

const api = inject(transportKey)!
const { data, error, loading, load, reload } = useStatus(api)
void load()

const warning = ref<HTMLButtonElement>()
const dialog = ref<InstanceType<typeof RoutingDialog>>()
const tiers = computed(() => data.value?.tiers ?? [])
const named = computed(() => data.value?.named_models ?? [])
const totals = computed(() => statusTotals(tiers.value, named.value))
const expired = computed(() => data.value?.expired_assignments ?? 0)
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
    <h2 class="sr-only">Models</h2>
    <p v-if="error" class="small error" role="alert">{{ error }}</p>

    <SmartTiers :tiers="tiers" :loaded="!!data" :loading="loading" @open="dialog?.open($event, 'tier')">
      <template #actions>
        <template v-if="expired > 0">
          <button ref="warning" type="button" class="icon-button error" popovertarget="expired-note"
            aria-label="Show expired tier assignments" title="Show expired tier assignments"><Icon name="info" /></button>
          <MenuPopover id="expired-note" :anchor="warning" aria-label="Expired tier assignments">
            <p class="expired-note small">
              {{ expired }} tier assignment{{ expired === 1 ? '' : 's' }} expired.
              Give those routes a tier again under “Add route evidence” below to use them.
            </p>
          </MenuPopover>
        </template>
        <span class="connections-badge small" :data-ready="data && totals.ready ? '' : undefined" role="status">{{ badge }}</span>
        <button type="button" class="icon-button" aria-label="Refresh status" title="Refresh status" @click="refresh"><Icon name="retry" /></button>
      </template>
    </SmartTiers>

    <div class="status-metric">
      <span class="status-caption">Active tier routes</span>
      <strong>{{ data ? totals.routes : '—' }}</strong>
      <span class="status-caption">Qualified routes outside cooldown</span>
    </div>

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

    <details>
      <summary>Add route evidence (optional)</summary>
      <EvidenceForm @saved="load()" />
    </details>

    <RoutingDialog ref="dialog" :tiers="tiers" :named="named" :strategy="data?.strategy ?? []" :named-strategy="data?.named_strategy ?? []" />
  </div>
</template>

<style scoped>
/* .page is a grid with its own gap, so the panel's block margins would double it. */
.page > :deep(.named-grid) { margin: 0; }
.expired-note { max-width: 280px; margin: 0; padding: 6px 8px; line-height: 1.5; }
.page :deep(.status-block > h3) { font-size: 16px; }
.sources { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 8px; margin: 0; padding: 0; list-style: none; }
</style>
