<script setup lang="ts">
import Icon from "../ui/Icon.vue";

const title = "Playground";
const text = "Chat, make an image, read text aloud. All on your free routes.";
</script>

<template>
  <section class="playground-card">
    <div>
      <h3 :aria-label="title"><span v-for="(letter, index) in title" :key="index" aria-hidden="true" :style="{ '--step': index }">{{ letter }}</span></h3>
      <p><template v-for="(word, index) in text.split(' ')" :key="index"><span :style="{ '--step': index + 4 }">{{ word }}</span>{{ " " }}</template></p>
    </div>
    <RouterLink to="/playground">Open Playground<Icon name="chevron" /><Icon name="chevron" /></RouterLink>
  </section>
</template>

<style scoped>
/* A picture card like ProviderTile: dark in both themes, so the text on it is always light. */
.playground-card { --art: 128px; color-scheme: dark; position: relative; display: grid; grid-template-rows: 1fr auto; gap: 14px; min-height: 184px; padding: 20px; border-radius: 14px; background: radial-gradient(circle at 100% 110%, #5c1540e6, transparent 45%), radial-gradient(circle at 82% 35%, #ffb88a66, transparent 45%), linear-gradient(120deg, #33093a, #8d2459 62%, #e0714f); color: #fff; transition: transform .15s ease-out; }
.playground-card:active { transform: scale(.985); }
.playground-card::before { content: ""; position: absolute; inset: 12px 20px 60px auto; width: var(--art); background: url(../assets/playground.svg) center / contain no-repeat; }
.playground-card > div { position: relative; padding-inline-end: calc(var(--art) + 12px); }
h3 { margin: 0; font-size: 20px; line-height: 1.2; }
p { margin: 6px 0 0; color: #ffffffd9; }
span { --hop: translateY(-7px) rotate(-5deg) scale(1.12); display: inline-block; }
p span { --hop: translateY(-4px); }
a { justify-self: end; display: flex; align-items: center; color: inherit; font-weight: 700; text-decoration: none; white-space: nowrap; }
/* The link covers the card, so a press anywhere opens it. */
a::after { content: ""; position: absolute; inset: 0; border-radius: 14px; transition: background .15s; }
a:hover::after { background: #ffffff0f; }
a:active::after { background: #00000026; }
a:focus-visible { outline: 0; }
a:focus-visible::after { outline: 2px solid var(--focus); outline-offset: 2px; }
a :deep(svg) { width: 18px; height: 18px; margin-inline-start: 4px; transition: transform .25s cubic-bezier(.2, .8, .2, 1); }
a :deep(svg + svg) { margin-inline-start: -10px; }
a:is(:hover, :focus-visible) :deep(svg) { transform: translateX(3px); }
a:is(:hover, :focus-visible) :deep(svg + svg) { transform: translateX(7px); }
.playground-card:is(:hover, :focus-within) span { animation: hop .5s cubic-bezier(.3, .7, .3, 1) calc(var(--step) * 35ms); }
@keyframes hop {
  35% { transform: var(--hop); color: #ffd36e; }
  70% { transform: translateY(2px); color: #ffb39a; }
}
@media (min-width: 768px) {
  .playground-card { --art: 170px; min-height: 180px; }
  .playground-card::before { inset: 0 200px 0 auto; }
  .playground-card > div { padding-inline-end: calc(var(--art) + 200px); }
  h3 { font-size: 24px; }
}
</style>
