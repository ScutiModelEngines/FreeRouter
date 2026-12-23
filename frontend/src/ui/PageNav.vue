<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ total: number; size: number }>()
const page = defineModel<number>('page', { required: true })
const last = computed(() => Math.max(0, Math.ceil(props.total / props.size) - 1))
</script>

<template>
  <nav v-if="last" class="pager" aria-label="Pages">
    <button class="secondary" type="button" :disabled="page === 0" @click="page--">Previous</button>
    <span class="muted small number" role="status">{{ page * size + 1 }}–{{ Math.min((page + 1) * size, total) }} of {{ total }}</span>
    <button class="secondary" type="button" :disabled="page === last" @click="page++">Next</button>
  </nav>
</template>

<style scoped>
.pager { display: flex; flex: none; align-items: center; justify-content: space-between; gap: 8px; }
</style>
