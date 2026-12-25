<script setup lang="ts">
import { ref } from 'vue'
import DataTable from '../ui/DataTable.vue'
import Icon from '../ui/Icon.vue'
import type { ChartTable, Series } from './format'

defineProps<{ title: string; icon?: string; note?: string; legend?: Series[]; line?: boolean; empty?: boolean; table?: ChartTable; panel?: { id: string; 'aria-labelledby': string } }>()
const asTable = ref(false)
const columns = (table: ChartTable) => table.head.map((label, at) => ({ id: `c${at}`, label, width: at ? 110 : 130, text: (row: ChartTable['rows'][number]) => row[at] }))
</script>

<template>
  <section class="chart-panel">
    <header>
      <Icon v-if="icon" :name="icon" />
      <div class="chart-title">
        <h3>{{ title }}</h3>
        <p v-if="note" class="muted small">{{ note }}</p>
      </div>
      <slot name="actions" />
      <button v-if="table" class="icon-button" type="button" :disabled="empty" :aria-pressed="asTable" :aria-label="`${asTable ? 'Show chart' : 'Show table'}: ${title}`"
        :title="asTable ? 'Show chart' : 'Show table'" @click="asTable = !asTable">
        <Icon :name="asTable ? 'analysis' : 'table'" />
      </button>
    </header>
    <div class="chart-main" v-bind="panel && { ...panel, role: 'tabpanel' }">
      <slot name="aside" />
      <div class="chart-column">
        <ul v-if="legend" class="chart-legend small" :class="{ line }">
          <li v-for="item in legend" :key="item.name"><i :style="{ background: item.color }" />{{ item.name }}</li>
        </ul>
        <div class="chart-body">
          <p v-if="empty" class="chart-empty muted">Nothing recorded in this time</p>
          <DataTable v-else-if="asTable && table" class="chart-table" :label="`Table: ${title}`" :columns="columns(table)" :rows="table.rows" :row-key="(_row, index) => index" />
          <slot v-else />
        </div>
      </div>
    </div>
  </section>
</template>
