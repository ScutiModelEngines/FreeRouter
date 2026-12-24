<script setup lang="ts" generic="T">
import { ref, watch } from 'vue'
import DataTable from '../ui/DataTable.vue'
import type { Column } from '../ui/columns'
import PageNav from '../ui/PageNav.vue'
import { usePages } from '../ui/usePages'

const props = defineProps<{ rows: T[]; columns: Column<T>[]; label: string; note?: (row: T) => string }>()
defineSlots<Record<string, (scope: { row: T }) => unknown>>()

const PAGE_SIZE = 50
const { page, offset } = usePages(() => props.rows.length, PAGE_SIZE)
const table = ref<{ toTop: () => void }>()
watch(page, () => table.value?.toTop())
</script>

<template>
  <div>
    <DataTable ref="table" class="bench-table small" :label="label" :columns="columns" :rows="rows.slice(offset, offset + PAGE_SIZE)" :row-key="(_row, index) => offset + index" :note="note">
      <template v-for="(_, name) in $slots" :key="name" #[name]="{ row }"><slot :name="name" :row="row" /></template>
    </DataTable>
    <PageNav v-model:page="page" class="table-pages" :total="rows.length" :size="PAGE_SIZE" />
  </div>
</template>

<style scoped>
.table-pages { margin-block-start: 12px; }
</style>
