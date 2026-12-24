<script setup lang="ts">
import type { Column } from '../ui/columns'
import { routerLabel } from './constants'
import PagedTable from './PagedTable.vue'
import type { PlanView } from './preview'

type Row = PlanView['routes'][number]
defineProps<{ routes: Row[] }>()
const COLUMNS: Column<Row>[] = [
  { id: 'model', label: 'Model', width: 145, text: (row) => row.model },
  { id: 'use', label: 'Use', width: 150, grow: true, text: (row) => row.use },
  { id: 'pricing', label: 'Pricing', width: 160, text: (row) => row.pricing },
]
</script>

<template>
  <PagedTable :rows="routes" :columns="COLUMNS" label="Scheduled routes" :note="(row) => routerLabel(row.router)">
    <template #details="{ row }">
      <template v-if="row.href"><dt>Source</dt><dd><a :href="row.href" target="_blank" rel="noopener noreferrer">OpenRouter pricing, {{ row.checked }}</a></dd></template>
    </template>
  </PagedTable>
</template>
