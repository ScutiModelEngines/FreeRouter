<script setup lang="ts">
import { computed, nextTick, onUnmounted, reactive, ref, useId, watch } from 'vue'
import type { FreeModel } from '../api/api'
import type { Column, RowAction } from '../ui/columns'
import BriefRowContent from '../ui/BriefRowContent.vue'
import DataTable from '../ui/DataTable.vue'
import Icon from '../ui/Icon.vue'
import SelectMenu from '../ui/SelectMenu.vue'
import { ROUTER_OPTIONS, TIER_LABELS, TIER_OPTIONS, tierLabel } from './constants'
import { isFiltering, namedMatches, NO_TIER } from './named-filter'

const BATCH = 6
const options = (all: string, rows: [string, string][]) => [['', all], ...rows].map(([value, label]) => ({ value, label }))
const PROVIDERS = options('All providers', ROUTER_OPTIONS)
const TIERS = options('All tiers', [...TIER_OPTIONS, [NO_TIER, 'Unassigned']])

const props = defineProps<{
  title: string; description: string; empty: string; pinned?: boolean
  choices: FreeModel[]; size: number; loaded: boolean; loading: boolean; pinning: string; full: boolean; droppable?: boolean
}>()
const emit = defineEmits<{
  open: [choice: FreeModel]; pin: [choice: FreeModel, button: HTMLElement]; drag: [choice?: FreeModel]; dropModel: []
}>()

const columns: Column<FreeModel>[] = [{ id: 'model', label: 'Model', width: 136, text: tierLabel }]
const modelId = (row: FreeModel) => row.id
const tierIcon = (row: FreeModel) => row.tier && TIER_LABELS[row.tier] ? `t-${row.tier}` : 'plug'
function availability(row: FreeModel) {
  if (row.available) return 'available'
  if (row.smart_routes?.some((route) => route.cooled) || row.routes?.some((route) => route.status === 'In cooldown')) return 'limited'
  return 'unavailable'
}
function summary(row: FreeModel) {
  const tier = row.tier ? TIER_LABELS[row.tier] ?? row.tier : 'Unassigned'
  const routes = row.routes?.length ?? 0
  return `${tier} · ${routes} catalog ${routes === 1 ? 'route' : 'routes'}`
}
const open = (row: FreeModel) => emit('open', row)
const actions = (row: FreeModel): RowAction[] => [{
  id: 'pin', icon: 'pin', label: row.pinned ? 'Unpin' : 'Pin',
  hint: !row.pinned && props.full ? 'Pin limit reached. Unpin one first.' : undefined,
  disabled: !!props.pinning || (props.full && !row.pinned),
  run: (button) => emit('pin', row, button),
}]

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

const table = ref<{ toTop: () => void }>()
const page = ref(0)
const pages = computed(() => Math.max(1, Math.ceil(found.value.length / props.size)))
const onPage = computed(() => found.value.slice(page.value * props.size, (page.value + 1) * props.size))
watch(pages, (count) => { if (page.value >= count) show(count - 1) })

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
  table.value?.toTop()
  fill()
}

watch(filter, () => show(0))
</script>

<template>
  <section class="connections-card named-group" :data-pinned="pinned || undefined"
    :data-drop="droppable ? (over ? 'over' : 'ready') : undefined" @dragenter="hover" @dragover="hover" @dragleave="leave" @drop="release">
    <div class="dash-head group-head">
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
    <DataTable ref="table" class="named-table" tabindex="0" :label="title" :columns="columns" :row-key="modelId" :note="summary" visually-hide-headings
      :rows="!loaded && loading ? undefined : onPage.slice(0, shown)" :aria-busy="loading || undefined"
      :pending-rows="Math.max(0, onPage.length - shown)" :empty="loaded ? (choices.length ? 'No model matches.' : empty) : undefined"
      :open="open" :actions="actions" :row-draggable="!pinning" @row-drag-start="start" @row-drag-end="emit('drag'); over = false">
      <template #identity="{ row }">
        <BriefRowContent :icon="tierIcon(row)" :data-available="row.available ? '' : undefined">
          <button class="row-open" type="button" aria-haspopup="dialog" :title="tierLabel(row)"
            :data-availability="availability(row)" :aria-label="`${tierLabel(row)}: ${availability(row)}`" @click="open(row)">{{ tierLabel(row) }}</button>
          <span class="small muted">{{ summary(row) }}</span>
        </BriefRowContent>
      </template>
    </DataTable>
    <nav class="pager" :aria-label="`${title} pages`">
      <button class="secondary" type="button" :disabled="page === 0" @click="show(page - 1)">Previous</button>
      <span class="small muted" role="status">Page {{ page + 1 }} of {{ pages }} · {{ filtering ? `${found.length} of ${choices.length}` : choices.length }} model{{ choices.length === 1 ? '' : 's' }}</span>
      <button class="secondary" type="button" :disabled="page >= pages - 1" @click="show(page + 1)">Next</button>
    </nav>
  </section>
</template>

<style scoped>
.named-grid > .named-group { display: flex; flex-direction: column; min-height: 0; container-type: inline-size; }
@media (max-width: 767px), (orientation: portrait) {
  .named-group { height: clamp(20rem, 54dvh, 36rem); }
}
.named-group[data-drop] { outline: 1px dashed var(--accent); outline-offset: -1px; }
.named-group[data-drop=over] { background: var(--accent-soft); }
.group-head > .row { flex: none; }
.group-filter { flex-wrap: wrap; }
.group-filter input { min-height: 36px; }
.group-filter .select-menu { flex: 0 1 180px; min-width: 0; }
.named-group > .named-table { flex: 1; min-height: 96px; overflow-y: auto; scrollbar-gutter: stable; background: transparent;
  margin-inline: 0 calc(-1 * var(--sb)); }
.named-table :deep(tbody td) { height: 56px; padding: 10px 0; }
.named-table :deep(.data-table .data-actions) { padding: 0; }
.named-table :deep(.table-empty) { margin: 0; }
.named-table :deep(.brief-badge .icon) { color: var(--muted); }
.named-table :deep([data-available] .brief-badge .icon),
.named-table :deep(.row-open[data-availability=available]) { color: var(--positive); }
.named-table :deep(.row-open[data-availability=limited]) { color: var(--warning); }
.named-table :deep(.row-open[data-availability=unavailable]) { color: var(--muted); }
.named-group[data-pinned] :deep(.row-actions .icon-button:not(:disabled)) { color: var(--accent); }
.pager { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-block-start: 0; }
.pager > span { text-align: center; }
@container (max-width: 559px) {
  .group-filter input { flex-basis: 100%; }
  .group-filter .select-menu { flex: 1 1 0; }
}
@container (max-width: 270px) {
  .pager { display: grid; grid-template-columns: 1fr 1fr; }
  .pager > span { grid-row: 1; grid-column: 1 / -1; }
}
@media (max-width: 767px) {
  .pager button, .group-filter input { min-height: 44px; }
}
</style>
