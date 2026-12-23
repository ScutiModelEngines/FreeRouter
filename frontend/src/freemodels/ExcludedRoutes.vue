<script setup lang="ts">
import { routerLabel } from './constants'
import PagedTable from './PagedTable.vue'
import type { PlanView } from './preview'

defineProps<{ routes: PlanView['excluded']; reasons: PlanView['reasons'] }>()
</script>

<template>
  <details>
    <summary>Excluded routes ({{ routes.length }})</summary>
    <ul class="bench-reasons small muted">
      <li v-for="[reason, count] in reasons" :key="reason">{{ count }} × {{ reason }}</li>
    </ul>
    <PagedTable v-slot="{ row }" :rows="routes" :columns="['Provider', 'Model', 'Reason']" label="Excluded routes">
      <td>{{ routerLabel(row.router) }}</td><td>{{ row.model_id }}</td><td class="bench-note">{{ row.reason }}</td>
    </PagedTable>
  </details>
</template>
