<script setup lang="ts">
import { computed } from 'vue'
import CopyButton from '../ui/CopyButton.vue'
import { markdownParts } from './markdown'

const props = defineProps<{ text: string }>()
const parts = computed(() => markdownParts(props.text))
</script>

<template>
  <div class="markdown">
    <template v-for="(part, index) in parts" :key="index">
      <div v-if="part.code !== undefined" class="block">
        <pre tabindex="0" aria-label="Code block"><code>{{ part.code }}</code></pre>
        <CopyButton label="Copy code" :get-text="() => part.code ?? ''" />
      </div>
      <!-- Model text is untrusted: only markdownParts may make this HTML. -->
      <div v-else class="prose" v-html="part.html" />
    </template>
  </div>
</template>

<style scoped>
.markdown, .prose { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }
.markdown { line-height: 1.6; overflow-wrap: anywhere; }
.block { position: relative; }
pre, .prose :deep(pre) { margin: 0; padding: 10px 14px; border: 1px solid var(--line); background: var(--code-bg); font-size: 13px; line-height: 1.5; white-space: pre-wrap; overflow-wrap: anywhere; }
.block pre { min-height: 44px; padding-inline-end: 48px; }
.prose :deep(:is(p, ul, ol, blockquote, h5, h6)) { margin: 0; }
.prose :deep(:is(ul, ol)) { padding-inline-start: 24px; }
.prose :deep(li + li), .prose :deep(li > :is(ul, ol, p + p, pre)) { margin-top: 4px; }
.prose :deep(:is(h5, h6)) { font-size: 14px; font-weight: 600; line-height: 1.4; }
.prose :deep(h5) { font-size: 16px; }
.prose :deep(blockquote) { padding-inline-start: 12px; border-inline-start: 2px solid var(--edge); color: var(--muted); }
.prose :deep(hr) { width: 100%; margin: 0; border: 0; border-top: 1px solid var(--line); }
.prose :deep(.table) { overflow-x: scroll; }
.prose :deep(table) { border-collapse: collapse; overflow-wrap: normal; }
.prose :deep(:is(th, td)) { padding: 6px 10px; border: 1px solid var(--line); }
.prose :deep(:is(th, td):not([style])) { text-align: start; }
</style>
