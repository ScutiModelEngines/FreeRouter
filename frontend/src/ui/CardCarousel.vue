<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

/** Cards in one endless row with the next ones in sight. It moves by itself until it is held, focused or paused. */
const props = withDefaults(defineProps<{ label: string; items: string[]; seconds?: number; waiting?: boolean }>(), { seconds: 5 })
const SLIDE_MS = 520
const SETTLE_MS = 120

const track = ref<HTMLElement>()
const count = computed(() => props.items.length)
// Three sets, so a card has a neighbour on both sides; the row always comes to rest in the middle set.
const cards = computed(() => count.value > 1 ? [...props.items, ...props.items, ...props.items] : props.items)
const at = ref(0)
const current = computed(() => count.value ? at.value % count.value : 0)
const paused = ref(false)
const held = ref(false)
const focused = ref(false)
const resting = computed(() => paused.value || held.value || focused.value || props.waiting)
let frame = 0
let settle: ReturnType<typeof setTimeout> | undefined
let target: number | undefined

const step = () => (track.value!.firstElementChild as HTMLElement).offsetWidth
function place(index: number) {
  at.value = index
  track.value!.scrollLeft = index * step()
}
function stop() {
  cancelAnimationFrame(frame)
  target = undefined
  if (track.value) track.value.style.scrollSnapType = ''
}
/** Same card, middle set. All copies of a card look the same, so nobody sees this jump. */
function centre() {
  if (held.value || target !== undefined || count.value < 2) return
  const index = Math.round(track.value!.scrollLeft / step())
  if (index < count.value || index >= 2 * count.value) place(count.value + index % count.value)
}
function onScroll() {
  at.value = Math.min(cards.value.length - 1, Math.max(0, Math.round(track.value!.scrollLeft / step())))
  clearTimeout(settle)
  settle = setTimeout(centre, SETTLE_MS)
}
// Not scrollTo({ behavior: 'smooth' }): browsers jump there when the system's animations are off.
function slideTo(index: number) {
  stop()
  const box = track.value!
  const from = box.scrollLeft, way = index * step() - from, begin = performance.now()
  target = index
  box.style.scrollSnapType = 'none'
  const move = (now: number) => {
    const part = Math.min(1, Math.max(0, now - begin) / SLIDE_MS)
    box.scrollLeft = from + way * (1 - (1 - part) ** 3)
    if (part < 1) frame = requestAnimationFrame(move)
    else stop()
  }
  frame = requestAnimationFrame(move)
}
const go = (by: number) => { if (count.value > 1 && target === undefined) slideTo(at.value + by) }

function onHold() { held.value = true; stop() }
function onRelease() { held.value = false; clearTimeout(settle); settle = setTimeout(centre, SETTLE_MS) }
// Only the card in the middle takes presses, so one on a neighbour lands on the row.
function onPress(event: MouseEvent) {
  if (event.target !== track.value) return
  const { left, width } = track.value!.getBoundingClientRect()
  go(event.clientX < left + width / 2 ? -1 : 1)
}
const onFocus = (event: FocusEvent) => { focused.value = (event.target as HTMLElement).matches(':focus-visible') }

const reset = () => { stop(); if (count.value) place(count.value > 1 ? count.value + current.value : 0) }
onMounted(() => { reset(); addEventListener('resize', reset) })
watch(count, () => nextTick(reset))
onBeforeUnmount(() => { stop(); clearTimeout(settle); removeEventListener('resize', reset) })
</script>

<template>
  <section class="card-carousel" :class="{ resting }" aria-roledescription="carousel" :aria-label="label" :style="{ '--seconds': `${seconds}s` }" @focusin="onFocus" @focusout="focused = false">
    <div ref="track" class="track" @scroll.passive="onScroll" @click="onPress" @touchstart.passive="onHold" @touchend.passive="onRelease" @touchcancel.passive="onRelease">
      <div v-for="(item, index) in cards" :key="index" class="slide" :class="{ current: index % count === current }" role="group" aria-roledescription="slide"
        :aria-label="`${index % count + 1} of ${count}`" :inert="index !== at || undefined"><slot :item="item" /></div>
    </div>
    <div v-if="count > 1" class="controls">
      <div class="dots">
        <button v-for="(item, index) in items" :key="item" type="button" :aria-label="`Card ${index + 1}`" :aria-current="index === current || undefined" @click="slideTo(count + index)">
          <!-- The filling dot is the timer. A hidden browser tab stops it as well. -->
          <i><b v-if="index === current" @animationend="go(1)" /></i>
        </button>
      </div>
      <button class="icon-button" type="button" :aria-label="paused ? 'Play' : 'Pause'" :title="paused ? 'Play' : 'Pause'" @click="paused = !paused">
        <svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path :d="paused ? 'M5 3l8 5-8 5z' : 'M5.5 3.5v9M10.5 3.5v9'" /></svg>
      </button>
    </div>
  </section>
</template>

<style scoped>
.card-carousel { --side: 10%; display: grid; grid-template-columns: minmax(0, 1fr); gap: 4px; min-width: 0; }
.track { display: flex; padding-inline: var(--side); scroll-padding-inline: var(--side); overflow-x: auto; scroll-snap-type: x mandatory; scrollbar-width: none; }
.track::-webkit-scrollbar { display: none; }
.slide { display: grid; flex: 0 0 100%; min-width: 0; scroll-snap-align: center; scroll-snap-stop: always; transform: scale(.9); opacity: .55; transition: transform .4s cubic-bezier(.2, .8, .2, 1), opacity .4s; will-change: transform; }
.slide.current { transform: none; opacity: 1; }
.controls { position: relative; display: flex; align-items: center; justify-content: center; min-height: 44px; }
.controls > .icon-button { position: absolute; inset-inline-end: calc(var(--page) + var(--icon-edge)); }
.controls .icon { fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
.dots { display: flex; }
.dots button { display: grid; place-items: center; min-width: 24px; height: 44px; padding: 0 5px; border: 0; background: none; }
.dots button:is(:hover, :active):not(:disabled) { background: none; }
.dots i { display: block; width: 8px; height: 8px; border-radius: 999px; background: var(--edge); overflow: hidden; }
.dots [aria-current] i { width: 32px; }
.dots b { display: block; height: 100%; border-radius: inherit; background: var(--text); transform-origin: left; animation: card-timer var(--seconds) linear both; }
.resting .dots b { animation-play-state: paused; }
@keyframes card-timer { from { transform: translateX(-100%); } }
</style>
