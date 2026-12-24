<script setup lang="ts">
import type { Column } from '../ui/columns'
import { routerLabel } from './constants'
import PagedTable from './PagedTable.vue'
import type { PlanView } from './preview'

type Row = PlanView['excluded'][number]
defineProps<{ routes: Row[]; reasons: PlanView['reasons'] }>()
const COLUMNS: Column<Row>[] = [
  { id: 'model', label: 'Model', width: 145, text: (row) => row.model_id },
  { id: 'reason', label: 'Reason', width: 150, grow: true, text: (row) => row.reason },
]
</script>

<template>
  <details>
    <summary>Excluded routes ({{ routes.length }})</summary>
    <ul class="bench-reasons small muted">
      <li v-for="[reason, count] in reasons" :key="reason">{{ count }} × {{ reason }}</li>
    </ul>
    <PagedTable :rows="routes" :columns="COLUMNS" label="Excluded routes" :note="(row) => routerLabel(row.router)" />
  </details>
</template>
