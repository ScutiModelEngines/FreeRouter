<script setup lang="ts">
import type { Overview } from '../api/api'
import { count, millis, percent, providerLabel, when } from './util'

defineProps<{ overview: Overview }>()
</script>

<template>
  <div class="dash-panels">
    <section class="connections-card">
      <h3>Tiers</h3>
      <p v-if="!overview.tiers.length" class="muted">No data</p>
      <dl v-else class="dash-facts">
        <template v-for="tier in overview.tiers" :key="tier.id">
          <dt>{{ tier.label }}</dt>
          <dd>
            <span :class="tier.available ? 'positive' : 'error'">{{ tier.available ? 'Ready' : 'Not ready' }}</span>,
            routes: {{ count(tier.routes) }}
          </dd>
        </template>
      </dl>
    </section>
    <section class="connections-card">
      <h3>Routes and recent results</h3>
      <dl class="dash-facts">
        <dt>Free routes</dt><dd>{{ count(overview.routes.free) }}</dd>
        <dt>Qualified routes</dt><dd>{{ count(overview.routes.qualified) }}</dd>
        <dt>Expired tier assignments</dt><dd>{{ count(overview.routes.expired_assignments) }}</dd>
        <dt>Recent success rate</dt><dd>{{ percent(overview.recent.success_rate) }}</dd>
        <dt>Recent first-token time</dt><dd>{{ millis(overview.recent.first_token_ms) }}</dd>
      </dl>
    </section>
    <section class="connections-card">
      <h3>Recently used routes</h3>
      <p v-if="!overview.recent_routes.length" class="muted">No route used yet.</p>
      <div v-else class="table-wrap" role="region" aria-label="Recently used routes" tabindex="0">
        <table>
          <thead><tr><th scope="col">Route</th><th scope="col">Last used</th><th scope="col">Success</th><th scope="col">First token</th></tr></thead>
          <tbody>
            <tr v-for="route in overview.recent_routes" :key="route.provider + ' ' + route.model">
              <td>{{ route.model }}<div class="muted small">{{ providerLabel(route.provider) }}</div></td>
              <td>{{ when(route.last_used_at) }}</td>
              <td>{{ percent(route.success_rate) }}</td>
              <td>{{ millis(route.first_token_ms) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
    <section class="connections-card">
      <h3>Active cooldowns</h3>
      <p v-if="!overview.cooldowns.length" class="muted">No active cooldowns.</p>
      <div v-else class="table-wrap" role="region" aria-label="Active cooldowns" tabindex="0">
        <table>
          <thead><tr><th scope="col">Route</th><th scope="col">Resets</th></tr></thead>
          <tbody>
            <tr v-for="route in overview.cooldowns" :key="route.provider + ' ' + route.model">
              <td>{{ route.model }}<div class="muted small">{{ providerLabel(route.provider) }}</div></td>
              <td>{{ when(route.until) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.connections-card { gap: 12px; }
</style>
