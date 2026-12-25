<script setup lang="ts">
import { computed, ref } from 'vue'
import type { FreeModel, FreeModels } from '../api/api'
import { routingDetails } from '../lib/freemodels-ui'
import Icon from '../ui/Icon.vue'
import ModelCard from './ModelCard.vue'
import { tierCards } from './tier-cards'

const TOP = 4
const TABS = [{ id: 'tier', label: 'Smart tiers' }, { id: 'named', label: 'Pinned models' }] as const
type Kind = typeof TABS[number]['id']

const props = defineProps<{ data: FreeModels | null; loading: boolean }>()
const emit = defineEmits<{ open: [choice: FreeModel, kind: Kind] }>()

const tab = ref<Kind>('tier')
const cards = computed(() => tab.value === 'tier'
  ? tierCards(props.data?.tiers ?? [])
  : (props.data?.named_models ?? []).filter((choice) => choice.pinned).slice(0, TOP)
      .map((choice) => ({ choice, routes: routingDetails(choice.smart_routes ?? []).active })))
</script>

<template>
  <section class="home-models" aria-label="Models">
    <div class="bar">
      <div class="pills" role="group" aria-label="Show">
        <button v-for="{ id, label } in TABS" :key="id" type="button" :aria-pressed="tab === id" @click="tab = id">{{ label }}</button>
      </div>
      <RouterLink class="icon-button" to="/models" aria-label="Show all models" title="Show all"><Icon name="chevron" /></RouterLink>
    </div>
    <div class="card-grid" :aria-busy="!data && loading || undefined">
      <template v-if="!data && loading"><span v-for="n in TOP" :key="n" class="blank freemodels-skeleton" aria-hidden="true" /></template>
      <ModelCard v-for="{ choice, routes } in cards" :key="choice.id" :choice="choice" :routes="routes" @click="emit('open', choice, tab)" />
    </div>
    <p v-if="data && !cards.length" class="muted">{{ tab === 'tier' ? 'No tier status was reported.' : 'No pinned models yet. Pin some on the Models page.' }}</p>
  </section>
</template>

<style scoped>
.home-models { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
.bar { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.bar > .icon-button { margin-inline-end: max(var(--icon-edge), var(--sb) - var(--page)); }
.pills { display: flex; gap: 8px; min-width: 0; }
.pills button { min-height: 44px; padding: 0 18px; border: 0; border-radius: 999px; background: var(--surface); color: var(--muted); font-weight: 600; white-space: nowrap; }
.pills button[aria-pressed=true] { background: var(--accent); color: var(--accent-ink); }
.blank { min-height: 190px; border-radius: 12px; }
</style>
