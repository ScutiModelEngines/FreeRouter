<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import type { FreeModel, FreeModels } from '../api/api'
import { routingDetails } from '../lib/freemodels-ui'
import Icon from '../ui/Icon.vue'
import { useSlidingHover } from '../ui/useSlidingHover'
import ModelCard from './ModelCard.vue'
import { tierCards } from './tier-cards'

const TOP = 4
const TABS = [{ id: 'tier', label: 'Smart tiers' }, { id: 'named', label: 'Pinned models' }] as const
type Kind = typeof TABS[number]['id']

const props = defineProps<{ data: FreeModels | null; loading: boolean }>()
const emit = defineEmits<{ open: [choice: FreeModel, kind: Kind] }>()

const tab = ref<Kind>('tier')
const id = useId()
const list = ref<HTMLElement>()
const { bar, enter } = useSlidingHover()
/** Both arrows go to the other one of the two tabs. */
function other() {
  const next = tab.value === 'tier' ? 1 : 0
  tab.value = TABS[next].id
  list.value?.querySelectorAll('button')[next].focus()
}
const cards = computed(() => tab.value === 'tier'
  ? tierCards(props.data?.tiers ?? [])
  : (props.data?.named_models ?? []).filter((choice) => choice.pinned).slice(0, TOP)
      .map((choice) => ({ choice, routes: routingDetails(choice.smart_routes ?? []).active })))
</script>

<template>
  <section class="home-models" aria-label="Models">
    <div class="bar">
      <div ref="list" class="steps" v-bind="bar" role="tablist" aria-label="Models" @keydown.left.prevent="other" @keydown.right.prevent="other">
        <button v-for="item in TABS" :id="`${id}-${item.id}`" :key="item.id" type="button" role="tab" :aria-selected="tab === item.id" :aria-controls="`${id}-panel`"
          :tabindex="tab === item.id ? 0 : -1" @click="tab = item.id" @pointerenter="enter">{{ item.label }}</button>
      </div>
      <RouterLink class="icon-button" to="/models" aria-label="Show all models" title="Show all"><Icon name="chevron" /></RouterLink>
    </div>
    <div :id="`${id}-panel`" class="card-grid" role="tabpanel" :aria-labelledby="`${id}-${tab}`" :aria-busy="!data && loading || undefined">
      <template v-if="!data && loading"><span v-for="n in TOP" :key="n" class="blank freemodels-skeleton" aria-hidden="true" /></template>
      <ModelCard v-for="{ choice, routes } in cards" :key="choice.id" :choice="choice" :routes="routes" @click="emit('open', choice, tab)" />
    </div>
    <p v-if="data && !cards.length" class="muted">{{ tab === 'tier' ? 'No tier status was reported.' : 'No pinned models yet. Pin some on the Models page.' }}</p>
  </section>
</template>

<style scoped>
.home-models { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; }
.bar { display: flex; align-items: center; justify-content: space-between; gap: 8px; border-bottom: 1px solid var(--line); }
.steps { border: 0; }
.bar > .icon-button { margin-inline-end: max(var(--icon-edge), var(--sb) - var(--page)); }
.blank { min-height: 190px; border-radius: 12px; }
</style>
