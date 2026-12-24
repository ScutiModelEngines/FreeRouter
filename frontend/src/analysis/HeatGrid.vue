<script setup lang="ts">
import { onBeforeUnmount } from 'vue'
import { hideTip, leaveTip, showTip } from '../ui/tip'

export interface HeatRow { name: string; cells: (number | null)[]; tips: string[]; end?: string }
/** `cells` go from 0 to 1. `columns` name some of them, by place. */
defineProps<{ rows: HeatRow[]; columns: { at: number; text: string }[]; low: string; high: string }>()

function hover(event: Event) {
  const cell = event.target as HTMLElement
  if (cell.dataset.tip) showTip(cell, cell.dataset.tip)
  else hideTip()
}

onBeforeUnmount(hideTip)
</script>

<template>
  <div class="heat" aria-hidden="true" @pointerover="hover" @pointerleave="leaveTip">
    <div v-for="row in rows" :key="row.name" class="heat-row">
      <span class="small muted heat-name">{{ row.name }}</span>
      <div class="heat-cells" :style="{ '--cells': row.cells.length }">
        <i v-for="(cell, index) in row.cells" :key="index" :class="{ none: cell === null }" :data-tip="row.tips[index]" :style="{ '--level': cell === null ? undefined : `${8 + cell * 92}%` }" />
      </div>
      <span v-if="row.end" class="small number heat-end">{{ row.end }}</span>
    </div>
    <div class="heat-row heat-foot">
      <span class="heat-name" />
      <div class="heat-cells small muted" :style="{ '--cells': rows[0]?.cells.length }">
        <span v-for="column in columns" :key="column.at" :style="{ gridColumn: `${column.at + 1} / span ${Math.min(3, rows[0].cells.length - column.at)}` }">{{ column.text }}</span>
      </div>
      <span v-if="rows[0]?.end" class="heat-end" />
    </div>
    <p class="heat-scale small muted">{{ low }}<i />{{ high }}</p>
  </div>
</template>
