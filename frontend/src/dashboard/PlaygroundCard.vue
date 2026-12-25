<script setup lang="ts">
const title = "Playground";
const text = "Chat, make an image, read text aloud. All on your free routes.";
</script>

<template>
  <section class="playground-card">
    <div>
      <h3 :aria-label="title"><span v-for="(letter, index) in title" :key="index" aria-hidden="true" :style="{ '--step': index }">{{ letter }}</span></h3>
      <p><template v-for="(word, index) in text.split(' ')" :key="index"><span :style="{ '--step': index + 4 }">{{ word }}</span>{{ " " }}</template></p>
    </div>
    <RouterLink class="primary" to="/playground">Open Playground</RouterLink>
  </section>
</template>

<style scoped>
/* A picture card like ProviderTile: dark in both themes, so the text on it is always light. */
.playground-card { --art: 128px; color-scheme: dark; position: relative; display: grid; grid-template-rows: 1fr auto; gap: 14px; min-height: 200px; padding: 20px; border-radius: 14px; background: radial-gradient(circle at 82% 35%, #ffb88a66, transparent 45%), linear-gradient(120deg, #33093a, #8d2459 62%, #e0714f); color: #fff; }
.playground-card::before { content: ""; position: absolute; inset: 12px 20px 76px auto; width: var(--art); background: url(../assets/playground.svg) center / contain no-repeat; }
.playground-card > div { position: relative; padding-inline-end: calc(var(--art) + 12px); }
h3 { margin: 0; font-size: 20px; line-height: 1.2; }
p { margin: 6px 0 0; color: #ffffffd9; }
span { --hop: translateY(-7px) rotate(-5deg) scale(1.12); display: inline-block; }
p span { --hop: translateY(-4px); }
.primary:not(.icon-button) { justify-self: end; min-height: 44px; padding: 0 20px; white-space: nowrap; }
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
