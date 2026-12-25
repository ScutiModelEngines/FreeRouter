<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import type { FreeModel } from '../api/api'
import { errorText } from '../dashboard/util'
import SelectMenu from '../ui/SelectMenu.vue'
import { TIER_OPTIONS } from './constants'

/** The tier the user gives every route of a named model. */
const props = defineProps<{ choice: FreeModel; save: (id: string, tier: string | null) => Promise<void> }>()

const AUTOMATIC = ''
const OPTIONS = [{ value: AUTOMATIC, label: 'Automatic', group: 0 }, ...TIER_OPTIONS.map(([value, label]) => ({ value, label, group: 1 }))]

const id = useId()
const pending = ref<string | null>(null)
const error = ref('')
const shown = computed(() => pending.value ?? props.choice.chosen_tier ?? AUTOMATIC)
watch(() => props.choice.id, () => { error.value = '' })

async function choose(tier: string) {
  pending.value = tier
  error.value = ''
  try {
    await props.save(props.choice.id, tier || null)
  } catch (caught) {
    error.value = errorText(caught)
  } finally {
    pending.value = null
  }
}
</script>

<template>
  <section class="routing-section tier-field" :aria-labelledby="`${id}-title`" :aria-busy="pending !== null">
    <div>
      <h3 :id="`${id}-title`">Tier</h3>
      <p class="routing-description">Used for every route of this model. A route still needs a free price and a passed test before the tier uses it.</p>
    </div>
    <div class="tier-control">
      <span class="tier-busy"><span v-if="pending !== null" class="spinner" /></span>
      <SelectMenu :value="shown" label="Tier" :options="OPTIONS" :disabled="pending !== null" @update:value="choose" />
    </div>
    <p v-if="error" class="small error" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
.tier-field { grid-template-columns: minmax(0, 1fr) auto; align-items: center; }
.tier-control { display: flex; align-items: center; gap: 8px; }
.tier-control :deep(.dropdown-button) { min-width: 124px; }
.tier-busy { display: grid; place-items: center; width: 13px; height: 13px; }
.error { grid-column: 1 / -1; }
@media (max-width: 767px) {
  .tier-field { grid-template-columns: minmax(0, 1fr); }
  .tier-control { flex-direction: row-reverse; justify-content: flex-end; }
}
</style>
