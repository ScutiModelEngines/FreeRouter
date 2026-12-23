<script setup lang="ts">
import { computed } from 'vue'
import type { Bar } from './format'

const props = defineProps<{ bars: Bar[] }>()
const top = computed(() => Math.max(...props.bars.map((bar) => bar.value), 0) || 1)
</script>

<template>
  <ul class="bar-list">
    <li v-for="(bar, index) in bars" :key="index">
      <span class="bar-name" :title="bar.name">{{ bar.name }}</span>
      <strong class="number">{{ bar.text }}</strong>
      <span class="bar-track"><i :style="{ width: `${bar.value / top * 100}%` }" /></span>
      <span v-if="bar.note" class="small muted bar-note">{{ bar.note }}</span>
    </li>
  </ul>
</template>
