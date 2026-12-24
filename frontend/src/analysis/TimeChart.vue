<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { axis, sum, thinned } from './format'
import type { Series } from './format'

const props = defineProps<{
  label: string
  kind: 'columns' | 'lines'
  series: Series[]
  ticks: string[]
  labels: string[]
  format: (value: number) => string
  /** The top of the axis, when it is known. */
  top?: number
}>()

const LEFT = 52, RIGHT = 12, TOP = 28, BOTTOM = 26, GAP = 2
const box = ref<HTMLElement>()
const width = ref(600)
const height = ref(300)
const at = ref<number | null>(null)

const size = computed(() => props.labels.length)
const slot = computed(() => (width.value - LEFT - RIGHT) / Math.max(size.value, 1))
const values = computed(() => axis(props.top ?? (Math.max(...props.labels.map((_, index) => {
  const all = props.series.map((item) => item.values[index] ?? 0)
  return props.kind === 'columns' ? sum(all) : Math.max(...all)
}), 0) || 1)))
const x = (index: number) => LEFT + (index + .5) * slot.value
const y = (value: number) => TOP + (1 - value / values.value[values.value.length - 1]) * (height.value - TOP - BOTTOM)

const shown = computed(() => thinned(props.ticks, 64 / slot.value))

/** A column from the baseline up: a gap between parts, a round end only on top. */
const columns = computed(() => props.labels.flatMap((_, index) => {
  const thick = Math.min(24, Math.max(2, slot.value - Math.max(GAP, slot.value * .25)))
  const parts = props.series.map((item) => ({ color: item.color, value: item.values[index] ?? 0 })).filter((part) => part.value > 0)
  let base = 0
  return parts.map(({ color, value }, place) => {
    const low = y(base) - (place ? GAP : 0), high = Math.min(y(base += value), low - 1)
    const left = x(index) - thick / 2, round = place === parts.length - 1 ? Math.min(4, thick / 2, low - high) : 0
    return { index, color, path: `M${left} ${low}V${high + round}q0 ${-round} ${round} ${-round}h${thick - 2 * round}q${round} 0 ${round} ${round}V${low}z` }
  })
}))

const lines = computed(() => props.series.map(({ name, color, values: points }) => ({
  name, color,
  path: points.map((value, index) => value === null ? '' : `${index && points[index - 1] !== null ? 'L' : 'M'}${x(index)} ${y(value)}`).join(''),
  // A value between two gaps has no line to show it.
  alone: points.flatMap((value, index) => value !== null && (points[index - 1] ?? null) === null && (points[index + 1] ?? null) === null
    ? [{ x: x(index), y: y(value) }] : []),
})))

/** One series of columns stays neutral; the pressed or highest column has the color. */
const solo = computed(() => props.kind === 'columns' && props.series.length === 1)
const peak = computed(() => {
  if (!solo.value) return null
  const all = props.series[0].values.map((value) => value ?? 0)
  const value = Math.max(...all, 0), index = all.indexOf(value)
  return value ? { index, left: x(index), top: y(value), text: props.format(value) } : null
})
const lit = computed(() => at.value ?? peak.value?.index)

const tip = computed(() => {
  const index = at.value
  if (index === null || index >= size.value) return null
  return {
    index, title: props.labels[index], left: x(index), flip: x(index) > width.value / 2,
    rows: props.series.map((item) => ({ name: item.name, color: item.color, value: item.values[index] })),
  }
})

function point(event: PointerEvent) {
  const place = event.clientX - box.value!.getBoundingClientRect().left - LEFT
  at.value = Math.min(size.value - 1, Math.max(0, Math.floor(place / slot.value)))
}
function key(event: KeyboardEvent) {
  const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
  if (!step) return
  event.preventDefault()
  at.value = Math.min(size.value - 1, Math.max(0, (at.value ?? size.value) + step))
}

let watcher: ResizeObserver | undefined
onMounted(() => {
  if (typeof ResizeObserver === 'undefined') return
  watcher = new ResizeObserver(([entry]) => { 
    width.value = entry.contentRect.width || width.value
    height.value = entry.contentRect.height || height.value
  })
  watcher.observe(box.value!)
})
onBeforeUnmount(() => watcher?.disconnect())
</script>

<template>
  <div ref="box" class="time-chart" tabindex="0" role="group" :aria-label="`${label}. Use the left and right arrow keys to read the values.`"
    @pointermove="point" @pointerdown="point" @pointerleave="$event.pointerType === 'touch' || (at = null)" @blur="at = null" @focus="at ??= size - 1" @keydown="key">
    <svg :width="width" :height="height" aria-hidden="true">
      <g v-for="value in values" :key="value">
        <line class="grid" :x1="LEFT" :x2="width - RIGHT" :y1="y(value)" :y2="y(value)" />
        <text :x="LEFT - 8" :y="y(value) + 4" text-anchor="end">{{ format(value) }}</text>
      </g>
      <text v-for="tick in shown" :key="tick.at" :x="x(tick.at)" :y="height - 6" text-anchor="middle">{{ tick.text }}</text>
      <template v-if="kind === 'columns'">
        <path v-for="(part, index) in columns" :key="index" :d="part.path" :style="{ fill: solo && part.index !== lit ? 'var(--chart-bar)' : part.color }" :class="{ dim: !solo && tip && tip.index !== part.index }" />
      </template>
      <template v-else>
        <line v-if="tip" class="cross" :x1="tip.left" :x2="tip.left" :y1="TOP" :y2="height - BOTTOM" />
        <g v-for="item in lines" :key="item.name" :style="{ stroke: item.color, fill: item.color }">
          <path class="trace" :d="item.path" />
          <circle v-for="dot in item.alone" :key="dot.x" :cx="dot.x" :cy="dot.y" r="4" stroke="none" />
        </g>
        <template v-if="tip">
          <template v-for="row in tip.rows" :key="row.name">
            <circle v-if="row.value !== null" class="mark" :cx="tip.left" :cy="y(row.value)" r="5" :style="{ fill: row.color }" />
          </template>
        </template>
      </template>
    </svg>
    <span v-if="peak && !tip" class="chart-peak small" :style="{ left: `${peak.left}px`, top: `${peak.top}px` }">{{ peak.text }}</span>
    <div v-if="tip" class="chart-tip small" :class="{ flip: tip.flip }" role="status" :style="{ left: tip.left + 'px' }">
      <span class="muted">{{ tip.title }}</span>
      <span v-for="row in tip.rows" :key="row.name"><i :style="{ background: row.color }" /><strong>{{ row.value === null ? 'No data' : format(row.value) }}</strong> {{ row.name }}</span>
    </div>
  </div>
</template>
