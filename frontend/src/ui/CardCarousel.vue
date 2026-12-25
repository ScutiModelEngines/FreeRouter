<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

/** Cards in one endless row with the next ones in sight. It moves by itself until it is held, focused or paused. */
const props = withDefaults(defineProps<{ label: string; items: string[]; seconds?: number; waiting?: boolean }>(), { seconds: 5 })
const SLIDE_MS = 520
const SETTLE_MS = 120

const track = ref<HTMLElement>()
const row = ref<HTMLElement>()
const count = computed(() => props.items.length)
// Three sets, so a card has a neighbour on both sides; the row always comes to rest in the middle set.
const cards = computed(() => count.value > 1 ? [...props.items, ...props.items, ...props.items] : props.items)
const at = ref(0)
const current = computed(() => count.value ? at.value % count.value : 0)
const paused = ref(false)
const held = ref(false)
const focused = ref(false)
const resting = computed(() => paused.value || held.value || focused.value || props.waiting)
let slide: Animation | undefined
let settle: ReturnType<typeof setTimeout> | undefined

const step = () => (row.value!.firstElementChild as HTMLElement).offsetWidth
function place(index: number) {
  at.value = index
  track.value!.scrollLeft = index * step()
}
function stop() {
  if (slide) slide.onfinish = null
  slide?.cancel()
  slide = undefined
  if (track.value) track.value.style.scrollSnapType = ''
}
/** Same card, middle set. All copies of a card look the same, so nobody sees this jump. */
function centre() {
  if (held.value || slide || count.value < 2) return
  const index = Math.round(track.value!.scrollLeft / step())
  if (index < count.value || index >= 2 * count.value) place(count.value + index % count.value)
}
function onScroll() {
  at.value = Math.min(cards.value.length - 1, Math.max(0, Math.round(track.value!.scrollLeft / step())))
  clearTimeout(settle)
  settle = setTimeout(centre, SETTLE_MS)
}
/** The row scrolls to its new place at once, and the browser slides it there from the old one.
 * Setting scrollLeft on every frame stutters: it waits for the page's other work, and Safari rounds it to whole pixels. */
function slideTo(index: number) {
  stop()
  const box = track.value!
  const from = box.scrollLeft
  box.style.scrollSnapType = 'none'
  place(index)
  const done = () => { stop(); centre() }
  slide = row.value!.animate?.([{ transform: `translateX(${box.scrollLeft - from}px)` }, { transform: 'none' }], { duration: SLIDE_MS, easing: 'cubic-bezier(.3, .7, .2, 1)' })
  if (slide) slide.onfinish = done
  else done()
}
const go = (by: number) => { if (count.value > 1 && !slide) slideTo(at.value + by) }

function onHold() { held.value = true }
function onRelease() { held.value = false; clearTimeout(settle); settle = setTimeout(centre, SETTLE_MS) }
// Only the card in the middle takes presses, so one on a neighbour lands on the row.
function onPress(event: MouseEvent) {
  if (event.target !== track.value && event.target !== row.value) return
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
      <div ref="row" class="row-of-cards">
        <div v-for="(item, index) in cards" :key="index" class="slide" :class="{ current: index % count === current }" role="group" aria-roledescription="slide"
          :aria-label="`${index % count + 1} of ${count}`" :inert="index !== at || undefined"><slot :item="item" /></div>
      </div>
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
.track { padding-inline: var(--side); scroll-padding-inline: var(--side); overflow-x: auto; scroll-snap-type: x mandatory; scrollbar-width: none; }
.track::-webkit-scrollbar { display: none; }
.row-of-cards { display: flex; }
.slide { display: grid; flex: 0 0 100%; min-width: 0; scroll-snap-align: center; scroll-snap-stop: always; transform: scale(.9); opacity: .55; transition: transform .52s cubic-bezier(.3, .7, .2, 1), opacity .52s; will-change: transform; }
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
:root:has(dialog[open]) .dots b, .resting .dots b { animation-play-state: paused; }
@keyframes card-timer { from { transform: translateX(-100%); } }
</style>
