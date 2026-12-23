<script setup lang="ts">
import { computed, nextTick, onUnmounted, reactive, ref, useId, watch } from 'vue'
import type { FreeModel } from '../api/api'
import Icon from '../ui/Icon.vue'
import SelectMenu from '../ui/SelectMenu.vue'
import { ROUTER_OPTIONS, TIER_LABELS, TIER_OPTIONS, tierLabel } from './constants'
import { isFiltering, namedMatches, NO_TIER } from './named-filter'

const BATCH = 6
const options = (all: string, rows: [string, string][]) => [['', all], ...rows].map(([value, label]) => ({ value, label }))
const PROVIDERS = options('All providers', ROUTER_OPTIONS)
const TIERS = options('All tiers', [...TIER_OPTIONS, [NO_TIER, 'Unassigned']])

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

const filter = reactive({ query: '', router: '', tier: '' })
const searching = ref(false)
const searchId = useId()
const searchButton = ref<HTMLButtonElement>()
const searchField = ref<HTMLInputElement>()
const filtering = computed(() => isFiltering(filter))
const found = computed(() => (filtering.value ? props.choices.filter((choice) => namedMatches(choice, filter)) : props.choices))

/** Closing clears the filters, so no hidden filter leaves models out. */
async function toggleSearch() {
  searching.value = !searching.value
  if (!searching.value) Object.assign(filter, { query: '', router: '', tier: '' })
  await nextTick()
  ;(searching.value ? searchField.value : searchButton.value)?.focus()
}

const page = ref(0)
const pages = computed(() => Math.max(1, Math.ceil(found.value.length / props.size)))
const onPage = computed(() => found.value.slice(page.value * props.size, (page.value + 1) * props.size))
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

function show(next: number) {
  page.value = next
  shown.value = BATCH
  fill()
}

watch(filter, () => show(0))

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
      <div class="row">
        <button ref="searchButton" class="icon-button" type="button" :aria-expanded="searching" :aria-controls="searchId"
          :aria-label="`${searching ? 'Close search of' : 'Search'} ${title.toLowerCase()}`" :title="searching ? 'Close search' : 'Search and filter'"
          @click="toggleSearch"><Icon :name="searching ? 'close' : 'search'" /></button>
        <slot />
      </div>
    </div>
    <div v-show="searching" :id="searchId" class="freemodels-filter group-filter" role="search" :aria-label="title">
      <input ref="searchField" v-model="filter.query" type="search" placeholder="Search model or route" :aria-label="`Search ${title.toLowerCase()}`"
        autocomplete="off" spellcheck="false" @keydown.esc.prevent="toggleSearch" />
      <SelectMenu v-model:value="filter.router" label="Provider" :options="PROVIDERS" />
      <SelectMenu v-model:value="filter.tier" label="Tier" :options="TIERS" />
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
        <div v-for="n in size - onPage.length" :key="'blank' + n" class="blank small muted" :aria-hidden="!(n === 1 && loaded && !found.length)">
          <template v-if="n === 1 && loaded && !found.length">{{ choices.length ? 'No model matches.' : empty }}</template>
        </div>
      </template>
    </div>
    <nav class="pager" :aria-label="`${title} pages`">
      <button class="secondary" type="button" :disabled="page === 0" @click="show(page - 1)">Previous</button>
      <span class="small muted" role="status">Page {{ page + 1 }} of {{ pages }} · {{ filtering ? `${found.length} of ${choices.length}` : choices.length }} model{{ choices.length === 1 ? '' : 's' }}</span>
      <button class="secondary" type="button" :disabled="page >= pages - 1" @click="show(page + 1)">Next</button>
    </nav>
  </section>
</template>

<style scoped>
.group-head { flex-wrap: nowrap; }
.group-head > .row { flex: none; }
.group-filter { flex-wrap: wrap; }
.group-filter input { min-height: 36px; background: var(--panel); }
.group-filter input:focus { background: var(--hover); }
.group-filter .select-menu { flex: 0 1 180px; min-width: 0; }
@container (max-width: 559px) {
  .group-filter input { flex-basis: 100%; }
  .group-filter .select-menu { flex: 1 1 0; }
}
.blank { display: grid; place-items: center; min-width: 0; padding: 0 8px; overflow: hidden; text-align: center; border: 1px dashed var(--line); border-radius: var(--radius); }
.pager { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-block-start: 10px; }
</style>
