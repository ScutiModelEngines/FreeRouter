<script setup lang="ts">
import { computed, ref } from 'vue'
import ChartPanel from './ChartPanel.vue'
import { number, part, sum } from './format'
import type { Slice } from './format'

const props = defineProps<{ title: string; icon: string; slices: Slice[]; /** What the whole counts. */ unit: string }>()
const GAP = 1.2
/** A tiny slice still shows. */
const THIN = 1
const at = ref<number | null>(null)
const total = computed(() => sum(props.slices.map((slice) => slice.value)))
/** Each arc in hundredths of the ring. Half a gap on both sides: an arc that touches the seam of the circle gets a spike there. */
const arcs = computed(() => {
  const gap = props.slices.filter((slice) => slice.value).length > 1 ? GAP : 0
  const shares = props.slices.map(({ value }) => value && Math.max(value / total.value * 100, gap + THIN))
  const all = sum(shares)
  let from = 0
  return props.slices.map((slice, index) => {
    const size = shares[index] / all * 100
    const arc = { color: slice.color, start: from + gap / 2, size: size && size - gap }
    from += size
    return arc
  })
})
const shown = computed(() => at.value === null ? null : props.slices[at.value])
</script>

<template>
  <ChartPanel class="donut-panel" :title="title" :icon="icon" :empty="!total">
    <div class="donut" @pointerleave="$event.pointerType === 'touch' || (at = null)">
      <ul>
        <li v-for="(slice, index) in slices" :key="slice.name" :class="{ dim: at !== null && at !== index }" @pointerenter="at = index">
          <i :style="{ background: slice.color }" /><span :title="slice.name">{{ slice.name }}</span><strong class="number">{{ part(slice.value, total) }}</strong>
        </li>
      </ul>
      <div class="donut-ring" aria-hidden="true">
        <svg viewBox="0 0 100 100">
          <template v-for="(arc, index) in arcs" :key="index">
            <circle v-if="arc.size" cx="50" cy="50" r="40" pathLength="100" :stroke="arc.color" :stroke-dasharray="`${arc.size} ${100 - arc.size}`" :stroke-dashoffset="-arc.start"
              :class="{ dim: at !== null && at !== index }" @pointerenter="at = index" />
          </template>
        </svg>
        <p><strong>{{ number(shown?.value ?? total) }}</strong><span class="muted">{{ unit }}</span></p>
      </div>
    </div>
  </ChartPanel>
</template>
