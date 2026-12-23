<script setup lang="ts" generic="T">
import { ref, watch } from 'vue'
import PageNav from '../ui/PageNav.vue'
import { usePages } from '../ui/usePages'

const props = defineProps<{ rows: T[]; columns: string[]; label: string }>()
defineSlots<{ default(scope: { row: T }): unknown }>()

const PAGE_SIZE = 50
const { page, offset } = usePages(() => props.rows.length, PAGE_SIZE)
const table = ref<HTMLElement>()
watch(page, () => { if (table.value) table.value.scrollTop = 0 })
</script>

<template>
  <div>
    <div ref="table" class="table-wrap bench-table small" role="region" :aria-label="label" tabindex="0">
      <table>
        <thead><tr><th v-for="column in columns" :key="column" scope="col">{{ column }}</th></tr></thead>
        <tbody>
          <tr v-for="(row, index) in rows.slice(offset, offset + PAGE_SIZE)" :key="offset + index"><slot :row="row" /></tr>
        </tbody>
      </table>
    </div>
    <PageNav v-model:page="page" class="table-pages" :total="rows.length" :size="PAGE_SIZE" />
  </div>
</template>

<style scoped>
.table-pages { margin-block-start: 12px; }
</style>
