<script setup lang="ts">
import { ref } from 'vue'
import Icon from '../ui/Icon.vue'
import type { ChartTable, Series } from './format'

defineProps<{ title: string; icon?: string; note?: string; legend?: Series[]; line?: boolean; empty?: boolean; table?: ChartTable }>()
const asTable = ref(false)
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
    <div class="chart-main">
      <slot name="aside" />
      <div class="chart-column">
        <ul v-if="legend" class="chart-legend small" :class="{ line }">
          <li v-for="item in legend" :key="item.name"><i :style="{ background: item.color }" />{{ item.name }}</li>
        </ul>
        <div class="chart-body">
          <p v-if="empty" class="chart-empty muted">Nothing recorded in this time</p>
          <div v-else-if="asTable && table" class="chart-table" tabindex="0" role="region" :aria-label="`Table: ${title}`">
            <table>
              <thead><tr><th v-for="name in table.head" :key="name" scope="col">{{ name }}</th></tr></thead>
              <tbody><tr v-for="(row, index) in table.rows" :key="index"><td v-for="(cell, place) in row" :key="place">{{ cell }}</td></tr></tbody>
            </table>
          </div>
          <slot v-else />
        </div>
      </div>
    </div>
  </section>
</template>
