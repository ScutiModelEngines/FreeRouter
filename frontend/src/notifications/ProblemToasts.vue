<script setup lang="ts">
import { computed } from 'vue'
import Icon from '../ui/Icon.vue'
import RetryButton from '../ui/RetryButton.vue'
import { closeProblem, problems } from './problems'

const shown = computed(() => problems.value.filter((problem) => !problem.closed))
</script>

<template>
  <TransitionGroup tag="div" name="toast" class="toasts" role="alert">
    <div v-for="problem in shown" :key="problem.text" class="toast">
      <Icon name="info" class="error" />
      <p><strong>{{ problem.text }}</strong><span v-if="problem.stale" class="small muted">Showing older data.</span></p>
      <RetryButton v-if="problem.retry" :retry="problem.retry" />
      <button class="icon-button" type="button" aria-label="Close message" title="Close" @click="closeProblem(problem.text)"><Icon name="close" /></button>
    </div>
  </TransitionGroup>
</template>

<style scoped>
.toasts { position: fixed; z-index: 40; inset: auto 16px 16px auto; display: grid; gap: 8px; width: min(400px, 100vw - 32px); pointer-events: none; }
.toast { display: flex; align-items: center; gap: 12px; min-width: 0; padding: 12px 8px 12px 16px; border-radius: var(--radius); background: var(--float); box-shadow: var(--lift); pointer-events: auto; }
.toast > .icon { flex: none; }
p { display: grid; flex: 1; min-width: 0; margin: 0; overflow-wrap: anywhere; }
strong { font-weight: 600; }
.toast-enter-active { transition: transform .28s cubic-bezier(.2, .8, .2, 1), opacity .2s; }
.toast-leave-active { transition: transform .18s ease-in, opacity .18s; }
.toast-enter-from { opacity: 0; transform: translateY(16px); }
.toast-leave-to { opacity: 0; transform: translateX(24px); }
@media (max-width: 767px) {
  .toasts { inset: calc(56px + env(safe-area-inset-top)) var(--page) auto; width: auto; }
  .toast-enter-from { transform: translateY(-16px); }
}
</style>
