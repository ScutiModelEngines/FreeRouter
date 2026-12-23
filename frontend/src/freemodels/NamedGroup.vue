<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import type { FreeModel } from '../api/api'
import Icon from '../ui/Icon.vue'
import { TIER_LABELS, tierLabel } from './constants'

const BATCH = 6

const props = defineProps<{
  title: string; description: string; empty: string
  choices: FreeModel[]; size: number; loaded: boolean; loading: boolean; pinning: string; full: boolean; droppable?: boolean
}>()
const emit = defineEmits<{
  open: [choice: FreeModel]; pin: [choice: FreeModel, event: Event]; drag: [choice?: FreeModel]; dropModel: []
}>()

const over = ref(false)
function start(choice: FreeModel, event: DragEvent) {
  event.dataTransfer?.setData('text/plain', choice.id) // Firefox starts no drag without data
  emit('drag', choice)
}
function hover(event: DragEvent) {
  if (!props.droppable) return
  event.preventDefault()
  over.value = true
}
function leave(event: DragEvent) {
  if (!(event.currentTarget as Node).contains(event.relatedTarget as Node | null)) over.value = false
}
function release(event: DragEvent) {
  over.value = false
  if (!props.droppable) return
  event.preventDefault()
  emit('dropModel')
}

const page = ref(0)
const pages = computed(() => Math.max(1, Math.ceil(props.choices.length / props.size)))
const onPage = computed(() => props.choices.slice(page.value * props.size, (page.value + 1) * props.size))
watch(pages, (count) => { page.value = Math.min(page.value, count - 1) })

// A page fills one batch per frame, so no single frame builds all of it.
const shown = ref(BATCH)
let frame = 0
function fill() {
  cancelAnimationFrame(frame)
  if (shown.value >= onPage.value.length) return
  frame = requestAnimationFrame(() => {
    shown.value += BATCH
    fill()
  })
}
watch(() => onPage.value.length, fill, { immediate: true })
onUnmounted(() => cancelAnimationFrame(frame))

function go(step: number) {
  page.value += step
  shown.value = BATCH
  fill()
}

const glyph = (choice: FreeModel) => (choice.tier && choice.tier in TIER_LABELS ? 't-' + choice.tier : 'plug')
</script>

<template>
  <section class="connections-section status-block" :data-drop="droppable ? (over ? 'over' : 'ready') : undefined"
    @dragenter="hover" @dragover="hover" @dragleave="leave" @drop="release">
    <div class="tiers-head group-head">
      <div>
        <h3>{{ title }}</h3>
        <p class="status-caption">{{ description }}</p>
      </div>
      <slot />
    </div>
    <div class="freemodels-tiers freemodels-named-models" :aria-busy="loading ? 'true' : undefined">
      <template v-if="!loaded && loading">
        <div v-for="n in size" :key="n" class="freemodels-tier freemodels-skeleton" aria-hidden="true">
          <span class="freemodels-skeleton-icon" /><span class="freemodels-skeleton-name" />
        </div>
      </template>
      <template v-else>
        <div v-for="choice in onPage.slice(0, shown)" :key="choice.id" class="freemodels-tile" :draggable="!pinning"
          :aria-busy="pinning === choice.id || undefined" @dragstart="start(choice, $event)" @dragend="emit('drag'); over = false">
          <button class="freemodels-tier freemodels-tier-button" type="button" :data-available="choice.available ? '' : undefined"
            aria-haspopup="dialog" @click="emit('open', choice)">
            <Icon :name="glyph(choice)" extra="freemodels-tier-icon" />
            <span class="freemodels-tier-copy">
              <span class="freemodels-tier-name" :title="tierLabel(choice)">{{ tierLabel(choice) }}</span>
              <span class="named-meta">
                <span class="tier-status">{{ choice.available ? 'Ready' : 'Unavailable' }}</span>
                <span>{{ choice.tier ? TIER_LABELS[choice.tier] ?? choice.tier : 'Unassigned' }}</span>
              </span>
            </span>
          </button>
          <button class="icon-button freemodels-pin" type="button" :disabled="!!pinning || (full && !choice.pinned)"
            :aria-pressed="choice.pinned ? 'true' : 'false'" :aria-label="`${choice.pinned ? 'Unpin' : 'Pin'} ${tierLabel(choice)}`"
            :title="choice.pinned ? 'Unpin' : full ? 'Pin limit reached. Unpin one first.' : 'Pin'" @click="emit('pin', choice, $event)">
            <Icon name="pin" />
          </button>
        </div>
        <div v-for="n in Math.max(0, onPage.length - shown)" :key="'pending' + n" class="freemodels-tier freemodels-skeleton" aria-hidden="true" />
        <!-- Blank slots keep the panel one size on every page. -->
        <div v-for="n in size - onPage.length" :key="'blank' + n" class="blank small muted" :aria-hidden="!(n === 1 && loaded && !choices.length)">
          <template v-if="n === 1 && loaded && !choices.length">{{ empty }}</template>
        </div>
      </template>
    </div>
    <nav class="pager" :aria-label="`${title} pages`">
      <button class="secondary" type="button" :disabled="page === 0" @click="go(-1)">Previous</button>
      <span class="small muted" role="status">Page {{ page + 1 }} of {{ pages }} · {{ choices.length }} model{{ choices.length === 1 ? '' : 's' }}</span>
      <button class="secondary" type="button" :disabled="page >= pages - 1" @click="go(1)">Next</button>
    </nav>
  </section>
</template>

<style scoped>
.group-head { flex-wrap: nowrap; }
.blank { display: grid; place-items: center; min-width: 0; padding: 0 8px; overflow: hidden; text-align: center; border: 1px dashed var(--line); border-radius: var(--radius); }
.pager { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-block-start: 10px; }
</style>
