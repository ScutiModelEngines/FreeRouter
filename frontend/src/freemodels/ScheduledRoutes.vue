<script setup lang="ts">
import { routerLabel } from './constants'
import PagedTable from './PagedTable.vue'
import type { PlanView } from './preview'

defineProps<{ routes: PlanView['routes'] }>()
</script>

<template>
  <PagedTable v-slot="{ row }" :rows="routes" :columns="['Provider', 'Model', 'Pricing', 'Use']" label="Scheduled routes">
    <td>{{ routerLabel(row.router) }}</td>
    <td>{{ row.model }}</td>
    <td>{{ row.pricing }}<template v-if="row.href"> · <a :href="row.href" target="_blank" rel="noopener noreferrer">OpenRouter pricing, {{ row.checked }}</a></template></td>
    <td>{{ row.use }}</td>
  </PagedTable>
</template>
