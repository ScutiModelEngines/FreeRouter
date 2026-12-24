<script setup lang="ts">
import RetryButton from './RetryButton.vue'

defineProps<{ message: string; retry: () => Promise<boolean> }>()
</script>

<template>
  <main class="connect-error">
    <section class="connect-panel" role="alert">
      <h1>Could not connect</h1>
      <p class="muted">{{ message }}</p>
      <RetryButton :retry="retry" />
    </section>
  </main>
</template>

<style scoped>
.connect-error { display: grid; place-items: center; min-height: min(100%, var(--view-height)); padding: 16px; }
.connect-panel { display: grid; justify-items: center; gap: 16px; width: 100%; max-width: 400px; padding: 32px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--panel); text-align: center; }
h1 { margin: 0; font-size: 22px; }
</style>
