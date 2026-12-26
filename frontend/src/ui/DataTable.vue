<script setup lang="ts" generic="T">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { columnsThatFit, splitActions } from './columns'
import type { Column, RowAction } from './columns'
import DetailDialog from './DetailDialog.vue'
import Icon from './Icon.vue'
import { narrow } from './narrow'
import { remembered } from './remembered'
import RowActions from './RowActions.vue'

/** Never scrolls sideways: columns that do not fit are only in the details of the row. */
const props = defineProps<{
  label: string
  /** Most important first. The first one names the row. */
  columns: Column<T>[]
  /** Without rows it shows skeletons, as many as the table with this label had last time. */
  rows?: T[]
  rowKey: (row: T, index: number) => string | number
  /** Small text under the name. */
  note?: (row: T) => string
  actions?: (row: T) => RowAction[]
  /** Takes the place of the details dialog. */
  open?: (row: T) => void
  /** The keys of the chosen rows. With it a press chooses a row and the actions are away: see usePicked. */
  picked?: ReadonlySet<string | number>
  rowDraggable?: boolean
  pendingRows?: number
  empty?: string
  visuallyHideHeadings?: boolean
}>()
const emit = defineEmits<{ rowDragStart: [row: T, event: DragEvent]; rowDragEnd: []; pick: [row: T] }>()
/** A slot named after a column draws its value, in the table and in the details. `details` adds to the details. */
defineSlots<Record<string, (scope: { row: T }) => unknown>>()

const root = ref<HTMLElement>()
const room = ref(0)
let watcher: ResizeObserver | undefined
onMounted(() => {
  room.value = root.value!.clientWidth
  if (typeof ResizeObserver === 'undefined') return
  watcher = new ResizeObserver(() => { room.value = root.value?.clientWidth || room.value })
  watcher.observe(root.value!)
})
onBeforeUnmount(() => watcher?.disconnect())

const mostActions = computed(() => Math.max(0, ...(props.actions ? props.rows ?? [] : []).map((row) => {
  const { shown, more } = splitActions(props.actions!(row), narrow.value)
  return shown.length + (more.length ? 1 : 0)
})))
const last = props.rows ? undefined : remembered(`table.${props.label}`, { rows: 5, actions: 0 }, () => props.rows && { rows: props.rows.length, actions: mostActions.value })
const actionRoom = computed(() => {
  if (!props.actions || props.picked) return 0
  const most = props.rows ? mostActions.value : last?.actions ?? 0
  return most && most * (narrow.value ? 46 : 34) + 16
})
const shown = computed(() => columnsThatFit(props.columns, room.value && Math.max(1, room.value - actionRoom.value)))
const rest = computed(() => shown.value.slice(1))

const name = (row: T) => String(props.columns[0].text(row))
const chosen = shallowRef<T>()
const detail = ref(false)
function show(row: T) {
  if (props.open) return props.open(row)
  chosen.value = row
  detail.value = true
}

defineExpose({ toTop: () => { if (root.value) root.value.scrollTop = 0 } })
</script>

<template>
  <div ref="root" class="table-wrap" role="region" :aria-label="label" :aria-busy="!rows || undefined">
    <table class="data-table">
      <thead :class="{ 'quiet-headings': visuallyHideHeadings }">
        <tr>
          <th scope="col"><span :class="{ 'sr-only': visuallyHideHeadings }">{{ columns[0].label }}</span></th>
          <th v-for="column in rest" :key="column.id" scope="col" :style="{ width: column.grow ? undefined : `${column.width}px` }"><span :class="{ 'sr-only': visuallyHideHeadings }">{{ column.label }}</span></th>
          <th v-if="actionRoom" scope="col" :style="{ width: `${actionRoom}px` }"><span class="sr-only">Actions</span></th>
        </tr>
      </thead>
      <tbody v-if="rows">
        <tr v-for="(row, index) in rows" :key="rowKey(row, index)" :draggable="rowDraggable || undefined"
          @dragstart="rowDraggable && emit('rowDragStart', row, $event)" @dragend="emit('rowDragEnd')">
          <td><slot name="identity" :row="row"><button class="row-open" type="button" :role="picked && 'checkbox'" :aria-checked="picked?.has(rowKey(row, index))" :aria-haspopup="picked ? undefined : 'dialog'" @click="picked ? emit('pick', row) : show(row)"><span v-if="picked" class="row-pick"><Icon name="check" /></span>{{ name(row) }}</button><div v-if="note" class="muted small">{{ note(row) }}</div></slot></td>
          <td v-for="column in rest" :key="column.id"><slot :name="column.id" :row="row">{{ column.text(row) }}</slot></td>
          <td v-if="actionRoom" class="data-actions"><RowActions :actions="actions!(row)" :name="name(row)" /></td>
        </tr>
      </tbody>
      <tbody v-if="!rows || pendingRows" aria-hidden="true">
        <tr v-for="n in rows ? pendingRows : Math.max(1, last?.rows ?? 5)" :key="n">
          <td><span class="skeleton-value wide" /><div v-if="note" class="small"><span class="skeleton-value" /></div></td>
          <td v-for="column in rest" :key="column.id"><span class="skeleton-value" /></td>
          <td v-if="actionRoom" />
        </tr>
      </tbody>
    </table>
    <p v-if="rows && !rows.length && empty" class="table-empty muted">{{ empty }}</p>
    <DetailDialog v-if="chosen" v-model:open="detail" :title="name(chosen)" :note="note?.(chosen)" :actions="actions?.(chosen)">
      <template v-for="column in columns.slice(1)" :key="column.id"><dt>{{ column.label }}</dt><dd><slot :name="column.id" :row="chosen">{{ column.text(chosen) }}</slot></dd></template>
      <slot name="details" :row="chosen" />
    </DetailDialog>
  </div>
</template>
