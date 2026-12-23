<script setup lang="ts">
import { computed } from 'vue'
import type { BenchmarkCoverage } from '../api/types'

const props = defineProps<{ coverage: BenchmarkCoverage[] }>()

const ready = computed(() => props.coverage.filter((item) => item.status === 'Ready'))
const testing = computed(() => props.coverage.filter((item) => item.status === 'Test scheduled'))
const waiting = computed(() => props.coverage.filter((item) => !ready.value.includes(item) && !testing.value.includes(item)))
const reasons = computed(() => {
  const groups = new Map<string, BenchmarkCoverage[]>()
  for (const item of waiting.value) {
    const reason = [item.status, ...item.reasons].map((text) => text.replace(/\.$/, '')).join('. ')
    groups.set(reason, [...groups.get(reason) ?? [], item])
  }
  return [...groups]
})
</script>

<template>
  <section class="coverage" aria-label="Smart coverage">
    <p class="coverage-lead"><strong>{{ ready.length }} of {{ coverage.length }}</strong> <span class="muted">tiers and models ready for Smart</span></p>
    <ul v-if="ready.length" class="coverage-names small" aria-label="Ready">
      <li v-for="item in ready" :key="item.id"><span class="dot ok" aria-hidden="true" />{{ item.label }}</li>
    </ul>
    <template v-if="testing.length">
      <h5 class="small muted">This run will test</h5>
      <ul class="coverage-names small" aria-label="This run will test">
        <li v-for="item in testing" :key="item.id"><span class="dot running" aria-hidden="true" />{{ item.label }}</li>
      </ul>
    </template>
    <details v-if="waiting.length">
      <summary>Not ready ({{ waiting.length }})</summary>
      <div class="coverage-reasons">
        <div v-for="[reason, items] in reasons" :key="reason" class="coverage-reason">
          <h5 class="small muted">{{ reason }}</h5>
          <ul class="coverage-names small" :aria-label="reason">
            <li v-for="item in items" :key="item.id">{{ item.label }}</li>
          </ul>
        </div>
      </div>
    </details>
  </section>
</template>

<style scoped>
.coverage, .coverage-reasons, .coverage-reason { display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; }
.coverage-reasons { gap: 16px; }
.coverage-reason { gap: 8px; }
.coverage-lead, h5 { margin: 0; }
h5 { font-weight: 400; }
.coverage > h5 { margin-block-start: 6px; }
.coverage-lead strong { font-size: 28px; line-height: 1.2; margin-inline-end: 4px; }
.coverage-names { display: flex; flex-wrap: wrap; gap: 6px; margin: 0; padding: 0; list-style: none; }
.coverage-names li { display: inline-flex; align-items: center; gap: 8px; min-height: 28px; padding: 0 10px; border: 1px solid var(--line); border-radius: var(--radius); }
</style>
