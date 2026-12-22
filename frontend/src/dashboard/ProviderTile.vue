<script setup lang="ts">
import type { OverviewProvider } from '../api/api'
import Icon from '../ui/Icon.vue'
import { count, health } from './util'

defineProps<{ provider: OverviewProvider }>()
</script>

<template>
  <RouterLink class="tile" :to="`/dashboard/${provider.id}`">
    <span class="row">
      <Icon :name="`p-${provider.id}`" />
      <strong class="grow">{{ provider.label }}</strong>
      <span class="row"><span class="dot" :class="health(provider.healthy).dot" aria-hidden="true" />{{ health(provider.healthy).text }}</span>
    </span>
    <dl class="dash-facts">
      <dt>Connection</dt><dd>{{ provider.connected ? 'Connected' : 'Not connected' }}</dd>
      <dt>Usable routes</dt><dd>{{ count(provider.available) }}</dd>
      <dt>Disabled routes</dt><dd>{{ count(provider.disabled) }}</dd>
      <dt>Cooled routes</dt><dd>{{ count(provider.cooled) }}</dd>
    </dl>
  </RouterLink>
</template>

<style scoped>
.tile { display: grid; gap: 12px; padding: 16px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); color: var(--text); text-decoration: none; }
.tile:hover { border-color: var(--accent); }
.tile:active { background: var(--pressed-bg); }
</style>
