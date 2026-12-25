<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { transportKey, type FreeModel, type FreeModels } from '../api/api'
import { routeTotals } from '../lib/freemodels-ui'
import CardCarousel from '../ui/CardCarousel.vue'
import Icon from '../ui/Icon.vue'
import MenuPopover from '../ui/MenuPopover.vue'
import { narrow } from '../ui/narrow'
import { press } from '../ui/usePress'
import { routerLabel, tierLabel } from './constants'
import ModelCard from './ModelCard.vue'
import { tierCards } from './tier-cards'

const props = defineProps<{ data: FreeModels | null; error: string; loading: boolean; reload: () => Promise<void> }>()
const emit = defineEmits<{ open: [choice: FreeModel] }>()
const api = inject(transportKey)!

const tiers = computed(() => props.data?.tiers ?? [])
const cards = computed(() => tierCards(tiers.value))
const ids = computed(() => cards.value.map(({ choice }) => choice.id))
const card = (id: string) => cards.value.find(({ choice }) => choice.id === id)!

const warning = ref<HTMLButtonElement>()
const totals = computed(() => routeTotals(tiers.value))
const expired = computed(() => props.data?.expired_assignments ?? 0)
const badge = computed(() => {
  if (!props.data) return props.error ? 'Status unavailable' : 'Loading…'
  if (!tiers.value.length) return 'No tier status'
  const { active, all } = totals.value
  return `${active} / ${all} route${all === 1 ? '' : 's'}`
})

async function renew(event: Event) {
  const result = await press(event.currentTarget as HTMLElement, () => api.renewFreeModelsEvidence(), { lazy: true, loading: 'Renewing', done: 'Renewed' })
  if (result?.ok) await props.reload()
}

function refresh(event: Event) {
  void press(event.currentTarget as HTMLElement, () => props.reload(), { lazy: true, tip: 'Refreshed' })
}
</script>

<template>
  <section class="connections-section status-block smart-tiers">
    <div class="tiers-head">
      <div>
        <h3>Smart tiers</h3>
        <p class="status-caption">Choose a tier to inspect route priority and routing strategy.</p>
      </div>
      <div class="row">
        <template v-if="expired > 0">
          <button ref="warning" type="button" class="icon-button error" popovertarget="expired-note"
            aria-label="Show expired tier assignments" title="Show expired tier assignments"><Icon name="info" /></button>
          <MenuPopover id="expired-note" :anchor="warning" aria-label="Expired tier assignments">
            <p class="expired-note small">
              {{ expired }} tier assignment{{ expired === 1 ? '' : 's' }} expired.
              Renew them only if those routes are still free. They do not expire again, so a provider that starts to charge could bill you.
            </p>
            <div class="expired-action"><button type="button" @click="renew">Renew all, no expiry</button></div>
          </MenuPopover>
        </template>
        <span class="connections-badge tiers-badge small" :data-ready="data && totals.active ? '' : undefined" role="status" title="Active routes out of all qualified routes. The rest are cooling down.">{{ badge }}</span>
        <button type="button" class="icon-button" aria-label="Refresh status" title="Refresh status" @click="refresh"><Icon name="retry" /></button>
      </div>
    </div>
    <CardCarousel v-if="narrow && cards.length" class="tier-carousel" label="Smart tiers" :items="ids">
      <template #default="{ item }"><ModelCard :choice="card(item).choice" :routes="card(item).routes" @click="emit('open', card(item).choice)" /></template>
    </CardCarousel>
    <span v-else-if="narrow && !data && loading" class="tier-blank freemodels-skeleton" aria-hidden="true" />
    <div v-else class="freemodels-tiers smart-tier-list" :aria-busy="loading ? 'true' : undefined">
      <template v-if="!data && loading">
        <div v-for="n in 4" :key="n" class="freemodels-tier freemodels-skeleton" aria-hidden="true">
          <span class="freemodels-skeleton-icon" /><span class="freemodels-skeleton-name" />
        </div>
      </template>
      <template v-else-if="data">
        <button v-for="{ choice, routes, first, glyph } in cards" :key="choice.id" class="freemodels-tier freemodels-tier-button"
          type="button" :data-available="choice.available ? '' : undefined" aria-haspopup="dialog" @click="emit('open', choice)">
          <span class="tier-title">
            <span>{{ tierLabel(choice) }}</span>
            <Icon :name="glyph" class="freemodels-tier-icon" />
          </span>
          <span class="tier-status">{{ choice.available ? 'Ready' : 'Unavailable' }}</span>
          <span class="tier-primary">
            <span>{{ first ? 'Top qualified route' : 'Active routes' }}</span>
            <strong :title="first?.model_id">{{ first ? first.model_id.split('/').pop() : 'No qualified route' }}</strong>
            <span v-if="first">{{ routerLabel(first.router) }}</span>
          </span>
          <span class="tier-link"><span>{{ routes.length }} route{{ routes.length === 1 ? '' : 's' }}</span><span>Details ›</span></span>
        </button>
        <p v-if="!cards.length" class="small muted">No FreeModels tier status was reported.</p>
      </template>
    </div>
  </section>
</template>

<style scoped>
.tiers-badge { width: auto; }
/* The neighbours of the middle card run off both screen edges. */
.tier-carousel { margin-inline: calc(-1 * var(--page)) calc(var(--sb) - var(--page)); }
/* No panel on phones, and the count and the buttons stand below the dots of the cards. */
@media (max-width: 767px) {
  .freemodels-status .smart-tiers.status-block { padding: 0; border-radius: 0; background: none; }
  .smart-tiers .tiers-head { display: contents; }
  .smart-tiers .tiers-head > .row { order: 1; justify-content: flex-end; margin-block-start: -12px; }
  .smart-tiers .tiers-badge { order: -1; margin-inline-end: auto; }
  .smart-tiers .tiers-head > .row > .icon-button:first-child { margin-inline-start: 0; }
}
.tier-blank { height: 226px; border-radius: 12px; }
.expired-note { max-width: 280px; margin: 0; padding: 6px 8px; line-height: 1.5; }
.expired-action { display: flex; justify-content: flex-end; padding: 2px 8px 6px; }
</style>
