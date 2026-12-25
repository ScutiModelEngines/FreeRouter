<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import type { FreeModel, FreeModels } from '../api/api'
import { routingDetails } from '../lib/freemodels-ui'
import Icon from '../ui/Icon.vue'
import { narrow } from '../ui/narrow'
import { portrait } from '../ui/portrait'
import TabList from '../ui/TabList.vue'
import ModelCard from './ModelCard.vue'
import { tierCards } from './tier-cards'

const TOP = 4
type Kind = 'tier' | 'named'

const props = defineProps<{ data: FreeModels | null; loading: boolean }>()
const emit = defineEmits<{ open: [choice: FreeModel, kind: Kind] }>()

const id = useId()
const tab = ref('tier')
const groups = computed(() => [
  { id: 'tier' as Kind, label: 'Smart tiers', none: 'No tier status was reported.', cards: tierCards(props.data?.tiers ?? []) },
  {
    id: 'named' as Kind, label: 'Pinned models', none: 'No pinned models yet. Pin some on the Models page.',
    cards: (props.data?.named_models ?? []).filter((choice) => choice.pinned).slice(0, TOP)
      .map((choice) => ({ choice, routes: routingDetails(choice.smart_routes ?? []).active })),
  },
])
/** Landscape has room for both groups; elsewhere tabs show one. */
const both = computed(() => !narrow.value && !portrait.value)
const shown = computed(() => both.value ? groups.value : groups.value.filter((group) => group.id === tab.value))
</script>

<template>
  <section class="home-models" :class="{ both }" aria-label="Models">
    <div v-if="!both" class="bar">
      <TabList v-model="tab" label="Models" :panel="id" :tabs="groups" />
      <RouterLink class="icon-button" to="/models" aria-label="Show all models" title="Show all"><Icon name="chevron" /></RouterLink>
    </div>
    <div v-for="group in shown" :id="both ? undefined : id" :key="group.id" class="group" :role="both ? 'group' : 'tabpanel'" :aria-labelledby="`${id}-${group.id}`">
      <div v-if="both" class="bar">
        <h3 :id="`${id}-${group.id}`">{{ group.label }}</h3>
        <RouterLink class="icon-button" to="/models" :aria-label="`Show all: ${group.label}`" title="Show all"><Icon name="chevron" /></RouterLink>
      </div>
      <div class="card-grid" :aria-busy="!data && loading || undefined">
        <template v-if="!data && loading"><span v-for="n in TOP" :key="n" class="blank freemodels-skeleton" aria-hidden="true" /></template>
        <ModelCard v-for="{ choice, routes } in group.cards" :key="choice.id" :choice="choice" :routes="routes" @click="emit('open', choice, group.id)" />
      </div>
      <p v-if="data && !group.cards.length" class="muted">{{ group.none }}</p>
    </div>
  </section>
</template>

<style scoped>
.home-models { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
.home-models.both { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.group { container-type: inline-size; min-width: 0; }
.bar { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.home-models > .bar { border-bottom: 1px solid var(--line); }
.group > .bar { margin-block-end: 8px; }
h3 { margin: 0; font-size: 15px; }
.steps { min-width: 0; border: 0; }
.bar > .icon-button { margin-inline-end: var(--icon-edge); }
.home-models:not(.both) > .bar > .icon-button, .group:last-child > .bar > .icon-button { margin-inline-end: max(var(--icon-edge), var(--sb) - var(--page)); }
.blank { min-height: 190px; border-radius: 12px; }
</style>
