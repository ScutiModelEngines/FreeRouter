<script setup lang="ts">
import { computed } from 'vue'
import { blocks } from './format'

const props = defineProps<{ role: string; content: unknown }>()
const parts = computed(() => blocks(props.content))
</script>

<template>
  <!-- Recorded text is untrusted: interpolation only, never v-html. -->
  <div class="message" :class="{ mine: role === 'user' }">
    <h4 class="sr-only">{{ role }}</h4>
    <template v-for="(part, index) in parts" :key="index">
      <details v-if="part.title && part.text" class="small">
        <summary>{{ part.title }}</summary>
        <pre tabindex="0">{{ part.text }}</pre>
      </details>
      <p v-else-if="part.title" class="small muted">{{ part.title }}</p>
      <div v-else-if="part.text" class="text" tabindex="0">{{ part.text }}</div>
    </template>
  </div>
</template>

<style scoped>
.message { display: grid; gap: 8px; min-width: 0; }
.text { max-height: 420px; overflow-y: auto; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.6; }
.mine .text { justify-self: end; max-width: min(100%, 80%); padding: 8px 12px; border-radius: var(--radius); background: var(--hover); }
summary { min-height: 34px; padding: 0 12px; color: var(--muted); }
details > pre { margin: 0; max-height: 320px; border-top: 1px solid var(--line); border-radius: 0; background: var(--panel); white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
