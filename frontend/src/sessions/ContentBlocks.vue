<script setup lang="ts">
import { computed } from 'vue'
import { blocks } from './format'

const props = defineProps<{ role: string; content: unknown }>()
const parts = computed(() => blocks(props.content))
</script>

<template>
  <div class="message">
    <h4 class="small muted">{{ role }}</h4>
    <template v-for="(part, index) in parts" :key="index">
      <p v-if="part.title" class="small muted">{{ part.title }}</p>
      <!-- Recorded text is untrusted: interpolation only, never v-html. -->
      <pre v-if="part.text" tabindex="0">{{ part.text }}</pre>
    </template>
  </div>
</template>

<style scoped>
.message { display: grid; gap: 4px; min-width: 0; }
h4 { margin: 0; text-transform: capitalize; }
pre { max-height: 320px; white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
