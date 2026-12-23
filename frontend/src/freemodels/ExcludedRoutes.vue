<script setup lang="ts">
import { ref, watch } from 'vue'
import PageNav from '../ui/PageNav.vue'
import { usePages } from '../ui/usePages'
import { routerLabel } from './constants'
import type { PlanView } from './preview'

const props = defineProps<{ routes: PlanView['excluded']; reasons: PlanView['reasons'] }>()

const PAGE_SIZE = 50
const { page, offset } = usePages(() => props.routes.length, PAGE_SIZE)
const table = ref<HTMLElement>()
watch(page, () => { if (table.value) table.value.scrollTop = 0 })
</script>

<template>
  <details>
    <summary>Excluded routes ({{ routes.length }})</summary>
    <ul class="bench-reasons small muted">
      <li v-for="[reason, count] in reasons" :key="reason">{{ count }} × {{ reason }}</li>
    </ul>
    <div ref="table" class="table-wrap bench-table small" role="region" aria-label="Excluded routes" tabindex="0">
      <table>
        <thead><tr><th scope="col">Provider</th><th scope="col">Model</th><th scope="col">Reason</th></tr></thead>
        <tbody>
          <tr v-for="(row, index) in routes.slice(offset, offset + PAGE_SIZE)" :key="offset + index">
            <td>{{ routerLabel(row.router) }}</td><td>{{ row.model_id }}</td><td class="bench-note">{{ row.reason }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <PageNav v-model:page="page" class="excluded-pages" :total="routes.length" :size="PAGE_SIZE" />
  </details>
</template>

<style scoped>
.excluded-pages { margin-block-start: 12px; }
</style>
