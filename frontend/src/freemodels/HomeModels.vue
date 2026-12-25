<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import type { FreeModel, FreeModels } from '../api/api'
import { routingDetails } from '../lib/freemodels-ui'
import Icon from '../ui/Icon.vue'
import TabList from '../ui/TabList.vue'
import ModelCard from './ModelCard.vue'
import { tierCards } from './tier-cards'

const TOP = 4
const TABS = [{ id: 'tier', label: 'Smart tiers' }, { id: 'named', label: 'Pinned models' }]
type Kind = 'tier' | 'named'

const props = defineProps<{ data: FreeModels | null; loading: boolean }>()
const emit = defineEmits<{ open: [choice: FreeModel, kind: Kind] }>()

const tab = ref('tier')
const id = useId()
const cards = computed(() => tab.value === 'tier'
  ? tierCards(props.data?.tiers ?? [])
  : (props.data?.named_models ?? []).filter((choice) => choice.pinned).slice(0, TOP)
      .map((choice) => ({ choice, routes: routingDetails(choice.smart_routes ?? []).active })))
</script>

<template>
  <section class="home-models" aria-label="Models">
    <div class="bar">
      <TabList v-model="tab" label="Models" :panel="id" :tabs="TABS" />
      <RouterLink class="icon-button" to="/models" aria-label="Show all models" title="Show all"><Icon name="chevron" /></RouterLink>
    </div>
    <div :id="id" class="card-grid" role="tabpanel" :aria-labelledby="`${id}-${tab}`" :aria-busy="!data && loading || undefined">
      <template v-if="!data && loading"><span v-for="n in TOP" :key="n" class="blank freemodels-skeleton" aria-hidden="true" /></template>
      <ModelCard v-for="{ choice, routes } in cards" :key="choice.id" :choice="choice" :routes="routes" @click="emit('open', choice, tab as Kind)" />
    </div>
    <p v-if="data && !cards.length" class="muted">{{ tab === 'tier' ? 'No tier status was reported.' : 'No pinned models yet. Pin some on the Models page.' }}</p>
  </section>
</template>

<style scoped>
.home-models { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
.bar { display: flex; align-items: center; justify-content: space-between; gap: 8px; border-bottom: 1px solid var(--line); }
.steps { min-width: 0; border: 0; }
.bar > .icon-button { margin-inline-end: max(var(--icon-edge), var(--sb) - var(--page)); }
.blank { min-height: 190px; border-radius: 12px; }
</style>
