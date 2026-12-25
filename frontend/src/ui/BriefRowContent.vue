<script setup lang="ts">
import Icon from './Icon.vue'

defineProps<{ icon?: string; badge?: boolean; badgeLabel?: string }>()
</script>

<template>
  <span class="brief-content">
    <span v-if="icon || badge" class="brief-badge" :role="badgeLabel ? 'img' : undefined" :aria-hidden="!badgeLabel || undefined"
      :aria-label="badgeLabel" :title="badgeLabel"><Icon v-if="icon" :name="icon" /></span>
    <span class="brief-copy"><slot /></span>
  </span>
</template>

<style scoped>
.brief-content { display: flex; align-items: center; gap: 12px; min-width: 0; }
.brief-badge { display: grid; place-items: center; flex: none; width: 36px; height: 36px; border-radius: var(--radius); background: var(--hover); }
.brief-badge .icon { width: 20px; height: 20px; }
.brief-copy { display: grid; min-width: 0; }
.brief-copy > :slotted(*) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
