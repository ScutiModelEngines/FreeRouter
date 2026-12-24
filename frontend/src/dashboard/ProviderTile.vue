<script setup lang="ts">
import type { OverviewProvider } from '../api/api'
import Icon from '../ui/Icon.vue'
import { count, health, providerLabel } from './util'

defineProps<{ id: string; provider?: OverviewProvider; loading: boolean }>()
</script>

<template>
  <RouterLink class="tile" :to="`/dashboard/${id}`" :aria-busy="loading || undefined">
    <span class="row">
      <strong>{{ providerLabel(id) }}</strong>
      <span class="grow"><Icon :name="`p-${id}`" /></span>
      <span v-if="loading" class="dash-value wide" />
      <span v-else class="row"><span class="dot" :class="health(provider?.healthy ?? null).dot" aria-hidden="true" />{{ health(provider?.healthy ?? null).text }}</span>
    </span>
    <dl class="dash-facts">
      <dt>Connection</dt><dd><span v-if="loading" class="dash-value wide" /><template v-else>{{ provider ? provider.connected ? 'Connected' : 'Not connected' : 'No data' }}</template></dd>
      <dt>Usable routes</dt><dd><span v-if="loading" class="dash-value" /><template v-else>{{ count(provider?.available) }}</template></dd>
      <dt>Disabled routes</dt><dd><span v-if="loading" class="dash-value" /><template v-else>{{ count(provider?.disabled) }}</template></dd>
      <dt>Cooled routes</dt><dd><span v-if="loading" class="dash-value" /><template v-else>{{ count(provider?.cooled) }}</template></dd>
    </dl>
  </RouterLink>
</template>

<style scoped>
.tile { display: grid; gap: 12px; padding: var(--gutter); border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); color: var(--text); text-decoration: none; }
.tile:hover { background: var(--hover); }
.tile:active { background: var(--pressed-bg); }
</style>
