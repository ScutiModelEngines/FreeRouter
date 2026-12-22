<script setup lang="ts">
import { inject } from 'vue'
import { transportKey } from '../api/api'
import AutoProbe from '../freemodels/AutoProbe.vue'
import BenchmarkRun from '../freemodels/BenchmarkRun.vue'
import { useStatus } from '../freemodels/useStatus'

const api = inject(transportKey)!
const { data, error, load, reload } = useStatus(api)
void load()
</script>

<template>
  <div class="page freemodels-card">
    <h2 class="sr-only">Benchmark</h2>
    <p v-if="error" class="small error" role="alert">{{ error }}</p>
    <BenchmarkRun :data="data" :reload="reload" />
    <AutoProbe />
  </div>
</template>

<style scoped>
.page :deep(.freemodels-benchmark-card h3) { font-size: 15px; }
</style>
