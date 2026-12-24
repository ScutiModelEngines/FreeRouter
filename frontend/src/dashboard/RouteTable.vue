<script setup lang="ts">
import { computed } from 'vue'
import type { Overview } from '../api/api'
import DataTable from '../ui/DataTable.vue'
import type { Column } from '../ui/columns'
import { millis, percent, providerLabel, relative, when } from './util'

type Row = { provider: string; model: string } & Partial<Overview['recent_routes'][number] & Overview['cooldowns'][number]>

/** Without `overview` the rows are skeletons. */
const props = withDefaults(defineProps<{ kind: 'recent' | 'cooldowns'; overview?: Overview; limit: number; offset?: number }>(), { offset: 0 })
const LABELS = { recent: 'Recently used routes', cooldowns: 'Active cooldowns' }
const ROUTE: Column<Row> = { id: 'route', label: 'Route', width: 150, text: (row) => row.model }
const COLUMNS: Record<typeof props.kind, Column<Row>[]> = {
  recent: [
    ROUTE,
    { id: 'used', label: 'Last used', width: 184, text: (row) => when(row.last_used_at) },
    { id: 'success', label: 'Success', width: 90, text: (row) => percent(row.success_rate) },
    { id: 'first', label: 'First token', width: 110, text: (row) => millis(row.first_token_ms) },
  ],
  cooldowns: [
    ROUTE,
    { id: 'until', label: 'Resets', width: 184, text: (row) => when(row.until) },
    { id: 'left', label: 'Time left', width: 130, text: (row) => relative(row.until!) },
  ],
}

const rows = computed<Row[] | undefined>(() =>
  (props.kind === 'recent' ? props.overview?.recent_routes : props.overview?.cooldowns)?.slice(props.offset, props.offset + props.limit))
</script>

<template>
  <p v-if="rows && !rows.length" class="muted">{{ kind === 'recent' ? 'No route used yet.' : 'No active cooldowns.' }}</p>
  <DataTable v-else :label="LABELS[kind]" :columns="COLUMNS[kind]" :rows="rows" :row-key="(row) => `${row.provider} ${row.model}`" :note="(row) => providerLabel(row.provider)" />
</template>
