<script setup lang="ts">
/** `heights` are the ones of the last visit: the stats panel, the two donuts, then each panel below. */
const props = defineProps<{ view: string; heights?: number[] }>()

/** The panels below the top row; the wide ones take a whole row. */
const WIDE: Record<string, boolean[]> = {
  traffic: [false, false, true], speed: [false, false, true], reliability: [true, true, true, true], tokens: [true], benchmarks: [],
}
const height = (index: number) => props.heights && { minHeight: `${props.heights[index]}px` }
</script>

<template>
  <div class="analysis-charts" :class="`view-${view}`" role="status">
    <span class="sr-only">Loading the charts…</span>
    <div class="analysis-top">
      <div class="analysis-skeleton first" :style="height(0)" />
      <div class="analysis-side" :style="height(1)"><div class="analysis-skeleton" /><div class="analysis-skeleton" /></div>
    </div>
    <div v-for="(wide, index) in WIDE[view]?.slice(0, heights && heights.length - 2)" :key="index" class="chart-panel blank" :class="{ wide }" :style="height(index + 2)" />
  </div>
</template>

<style scoped>
.first { min-height: 440px; }
.blank { min-height: 260px; animation: freemodels-pulse 1.2s ease-in-out infinite; }
@media (max-width: 767px) { .first { min-height: 633px; } }
</style>
