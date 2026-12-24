<script setup lang="ts">
import type { Overview } from '../api/api'
import { millis, percent, providerLabel, when } from './util'

/** Without `overview` the rows are skeletons. */
const props = withDefaults(defineProps<{ kind: 'recent' | 'cooldowns'; overview?: Overview; limit: number; offset?: number }>(), { offset: 0 })
const LABELS = { recent: 'Recently used routes', cooldowns: 'Active cooldowns' }
const HEADS = { recent: ['Route', 'Last used', 'Success', 'First token'], cooldowns: ['Route', 'Resets'] }

function rows() {
  if (props.kind === 'recent') {
    return props.overview!.recent_routes.slice(props.offset, props.offset + props.limit)
      .map((route) => ({ ...route, cells: [when(route.last_used_at), percent(route.success_rate), millis(route.first_token_ms)] }))
  }
  return props.overview!.cooldowns.slice(props.offset, props.offset + props.limit).map((route) => ({ ...route, cells: [when(route.until)] }))
}
</script>

<template>
  <p v-if="overview && !rows().length" class="muted">{{ kind === 'recent' ? 'No route used yet.' : 'No active cooldowns.' }}</p>
  <div v-else class="table-wrap" role="region" :aria-label="LABELS[kind]" :aria-busy="!overview || undefined" tabindex="0">
    <table :class="{ 'phone-rows': kind === 'cooldowns' }">
      <thead><tr><th v-for="head in HEADS[kind]" :key="head" scope="col">{{ head }}</th></tr></thead>
      <tbody v-if="overview">
        <tr v-for="route in rows()" :key="route.provider + ' ' + route.model">
          <td>{{ route.model }}<div class="muted small">{{ providerLabel(route.provider) }}</div></td>
          <td v-for="(cell, index) in route.cells" :key="index">{{ cell }}</td>
        </tr>
      </tbody>
      <tbody v-else aria-hidden="true">
        <tr v-for="n in 5" :key="n">
          <td><span class="dash-value wide" /><div class="small"><span class="dash-value" /></div></td>
          <td v-for="head in HEADS[kind].slice(1)" :key="head"><span class="dash-value" /></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
td:first-child { overflow-wrap: anywhere; }
table:not(.phone-rows) td:first-child { min-width: 180px; }
td:not(:first-child), th { white-space: nowrap; }
</style>
