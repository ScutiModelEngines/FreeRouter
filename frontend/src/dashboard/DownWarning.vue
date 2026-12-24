<script setup lang="ts">
import type { OverviewProvider } from '../api/api'
import Icon from '../ui/Icon.vue'
import { providerLabel, relative, when } from './util'

defineProps<{ providers: OverviewProvider[] }>()
</script>

<template>
  <div class="down" role="status">
    <RouterLink v-for="{ id, down_since } in providers" :key="id" :to="`/dashboard/${id}`">
      <Icon name="info" />
      <span class="grow"><strong>{{ providerLabel(id) }} is down.</strong> <span :title="when(down_since)">Checks started to fail {{ relative(down_since!) }}.</span></span>
      <Icon name="chevron" />
    </RouterLink>
  </div>
</template>

<style scoped>
.down { display: grid; gap: 8px; }
a { display: flex; align-items: center; gap: 12px; min-height: 44px; box-sizing: border-box; padding: 10px var(--gutter); border: 1px solid color-mix(in srgb, var(--error) 55%, var(--edge)); border-radius: var(--radius); background: color-mix(in srgb, var(--error) 10%, var(--surface)); color: var(--text); text-decoration: none; }
a:hover { background: color-mix(in srgb, var(--error) 16%, var(--surface)); }
a:active { background: color-mix(in srgb, var(--error) 22%, var(--surface)); }
a > .icon { flex: none; }
a > .icon:first-child { color: var(--error); }
.grow { min-width: 0; }
</style>
