<script setup lang="ts">
import { computed } from 'vue'
import type { FreeModel } from '../api/api'
import { activeTierRoutes } from '../lib/freemodels-ui'
import Icon from '../ui/Icon.vue'
import { routerLabel, tierLabel } from './constants'

const props = defineProps<{ tiers: FreeModel[]; loaded: boolean; loading: boolean }>()
const emit = defineEmits<{ open: [choice: FreeModel] }>()

const RANK = ['extreme', 'heavy', 'standard', 'light']
const key = (choice: FreeModel) => choice.id.replace(/^freemodels-/, '')
const cards = computed(() => [...props.tiers]
  .sort((a, b) => Number(!a.available) - Number(!b.available) || RANK.indexOf(key(a)) - RANK.indexOf(key(b)))
  .map((choice) => {
    const routes = activeTierRoutes(choice)
    return { choice, routes, first: routes[0], glyph: RANK.includes(key(choice)) ? 't-' + key(choice) : 'plug' }
  }))
</script>

<template>
  <section class="connections-section status-block">
    <div class="tiers-head">
      <div>
        <h3>Smart tiers</h3>
        <p class="status-caption">Choose a tier to inspect route priority and routing strategy.</p>
      </div>
      <div class="row"><slot name="actions" /></div>
    </div>
    <div class="freemodels-tiers smart-tier-list" :aria-busy="loading ? 'true' : undefined">
      <template v-if="!loaded && loading">
        <div v-for="n in 4" :key="n" class="freemodels-tier freemodels-skeleton" aria-hidden="true">
          <span class="freemodels-skeleton-icon" /><span class="freemodels-skeleton-name" />
        </div>
      </template>
      <template v-else-if="loaded">
        <button v-for="{ choice, routes, first, glyph } in cards" :key="choice.id" class="freemodels-tier freemodels-tier-button"
          type="button" :data-available="choice.available ? '' : undefined" aria-haspopup="dialog" @click="emit('open', choice)">
          <span class="tier-title">
            <Icon :name="glyph" extra="freemodels-tier-icon" />
            <span>{{ tierLabel(choice) }}</span>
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
