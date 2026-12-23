<script setup lang="ts">
import { computed } from 'vue'
import Icon from '../ui/Icon.vue'
import type { Bar } from './format'

const props = defineProps<{ bars: Bar[] }>()
const top = computed(() => Math.max(...props.bars.map((bar) => bar.value), 0) || 1)
</script>

<template>
  <ul class="bar-list">
    <li v-for="(bar, index) in bars" :key="index">
      <span class="bar-icon"><Icon :name="bar.icon" /></span>
      <span class="bar-text">
        <span class="bar-name" :title="bar.name">{{ bar.name }}</span>
        <span v-if="bar.note" class="small muted bar-note" :title="bar.note">{{ bar.note }}</span>
      </span>
      <span class="bar-track"><i :style="{ width: `${bar.value / top * 100}%` }" /></span>
      <strong class="number">{{ bar.text }}</strong>
    </li>
  </ul>
</template>
