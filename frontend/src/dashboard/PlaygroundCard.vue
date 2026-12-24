<template>
  <section class="playground-card">
    <div>
      <h3>Playground</h3>
      <p>Chat, make an image, read text aloud. All on your free routes.</p>
    </div>
    <RouterLink class="primary" to="/playground">Open Playground</RouterLink>
  </section>
</template>

<style scoped>
/* A picture card like ProviderTile: dark in both themes, so the text on it is always light. */
.playground-card { --art: 150px; color-scheme: dark; position: relative; display: grid; align-content: center; justify-items: start; gap: 14px; min-height: 190px; padding: 20px calc(var(--art) + 26px) 20px 20px; border-radius: 14px; background: radial-gradient(circle at 82% 35%, #ffb88a66, transparent 45%), linear-gradient(120deg, #33093a, #8d2459 62%, #e0714f); color: #fff; }
.playground-card::before { content: ""; position: absolute; inset: 0 16px 0 auto; width: var(--art); background: url(../assets/playground.svg) center / contain no-repeat; }
h3 { margin: 0; font-size: 20px; line-height: 1.2; }
p { margin: 6px 0 0; color: #ffffffd9; }
.primary:not(.icon-button) { min-height: 44px; padding: 0 20px; white-space: nowrap; }
@media (min-width: 768px) {
  .playground-card { --art: 170px; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 24px; min-height: 180px; padding-inline-end: calc(var(--art) + 100px); }
  .playground-card::before { inset-inline-end: 50px; }
  h3 { font-size: 24px; }
}
</style>
