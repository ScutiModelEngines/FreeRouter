<script setup lang="ts">
import { computed, inject } from 'vue'
import { useRoute } from 'vue-router'
import { transportKey } from '../api/api'
import BenchmarkHistory from '../freemodels/BenchmarkHistory.vue'
import BenchmarkRun from '../freemodels/BenchmarkRun.vue'
import { useStatus } from '../freemodels/useStatus'

const api = inject(transportKey)!
const route = useRoute()
const { data, error, loading, load, reload } = useStatus(api)
void load(true) // disabled routes too

const view = computed(() => String(route.params.view || 'setup'))
const history = computed(() => view.value === 'history')
</script>

<template>
  <div class="page freemodels-card">
    <h2 class="sr-only">Benchmark</h2>
    <nav class="segmented" aria-label="Benchmark sections">
      <RouterLink to="/benchmark" :aria-current="history ? undefined : 'page'">Benchmark</RouterLink>
      <RouterLink to="/benchmark/history" :aria-current="history ? 'page' : undefined">History</RouterLink>
    </nav>
    <p v-if="error" class="small error" role="alert">{{ error }}</p>
    <!-- Hidden, not removed: the choices, the plan and a live run stay while History is open. -->
    <BenchmarkRun :hidden="history" :step="view" :data="data" :loading="loading" :reload="reload" />
    <BenchmarkHistory v-if="history" />
  </div>
</template>
