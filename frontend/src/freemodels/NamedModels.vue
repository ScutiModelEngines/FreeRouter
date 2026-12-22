<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { transportKey } from '../api/api'
import type { FreeModel } from '../api/api'
import Icon from '../ui/Icon.vue'
import { pressOnly } from '../ui/usePress'
import { errorText, TIER_LABELS, tierLabel } from './constants'

const props = defineProps<{ models: FreeModel[]; loaded: boolean; loading: boolean }>()
const emit = defineEmits<{ open: [choice: FreeModel]; changed: [] }>()

const api = inject(transportKey)!
const pinning = ref('')
const error = ref('')

const groups = computed(() => [
  { title: 'Pinned named models', description: 'Quick access in your chat model picker.', skeletons: 4,
    choices: props.models.filter((item) => item.pinned), empty: 'No pinned named model. Pin one from the list of other models.' },
  { title: 'Other named models', description: 'Inspect routing or pin a model for quick access.', skeletons: 2,
    choices: props.models.filter((item) => !item.pinned), empty: 'Every named model is pinned.' },
])

const glyph = (choice: FreeModel) => (choice.tier && choice.tier in TIER_LABELS ? 't-' + choice.tier : 'plug')

async function togglePin(choice: FreeModel, event: Event) {
  if (pinning.value) return
  pressOnly(event.currentTarget as HTMLElement)
  pinning.value = choice.id
  error.value = ''
  try {
    await api.putFreeModelsPinned(choice.id, !choice.pinned)
    emit('changed')
  } catch (failure) {
    error.value = errorText(failure)
  } finally {
    pinning.value = ''
  }
}
</script>

<template>
  <p v-if="error" class="small error result-note" role="alert">{{ error }}</p>
  <div class="named-grid">
    <section v-for="group in groups" :key="group.title" class="connections-section status-block">
      <h3>{{ group.title }}</h3>
      <p class="status-caption">{{ group.description }}</p>
      <div class="freemodels-tiers freemodels-named-models" :aria-busy="loading ? 'true' : undefined">
        <template v-if="!loaded && loading">
          <div v-for="n in group.skeletons" :key="n" class="freemodels-tier freemodels-skeleton" aria-hidden="true">
            <span class="freemodels-skeleton-icon" /><span class="freemodels-skeleton-name" />
          </div>
        </template>
        <template v-else-if="loaded">
          <div v-for="choice in group.choices" :key="choice.id" class="freemodels-tile">
            <button class="freemodels-tier freemodels-tier-button" type="button" :data-available="choice.available ? '' : undefined"
              aria-haspopup="dialog" @click="emit('open', choice)">
              <Icon :name="glyph(choice)" extra="freemodels-tier-icon" />
              <span class="freemodels-tier-copy">
                <span class="freemodels-tier-name">{{ tierLabel(choice) }}</span>
                <span class="named-meta">
                  <span class="tier-status">{{ choice.available ? 'Ready' : 'Unavailable' }}</span>
                  <span>{{ choice.tier ? TIER_LABELS[choice.tier] ?? choice.tier : 'Unassigned' }}</span>
                </span>
              </span>
            </button>
            <button class="icon-button freemodels-pin" type="button" :disabled="pinning === choice.id"
              :aria-pressed="choice.pinned ? 'true' : 'false'" :aria-label="`${choice.pinned ? 'Unpin' : 'Pin'} ${tierLabel(choice)}`"
              :title="choice.pinned ? 'Unpin' : 'Pin'" @click="togglePin(choice, $event)">
              <Icon name="pin" />
            </button>
          </div>
          <p v-if="!group.choices.length" class="small muted">{{ group.empty }}</p>
        </template>
      </div>
    </section>
  </div>
</template>
