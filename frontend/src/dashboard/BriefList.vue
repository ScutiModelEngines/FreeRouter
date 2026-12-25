<script setup lang="ts">
import Icon from '../ui/Icon.vue'
import { providerLabel } from './util'

/** Without `items` it shows skeletons. With `openable` a press on a row asks for its details. */
withDefaults(defineProps<{ label: string; empty: string; items?: { id: string; name: string; time: string; provider?: string }[]; icons?: boolean; blanks?: number; openable?: boolean }>(), { blanks: 5 })
defineEmits<{ open: [id: string] }>()
</script>

<template>
  <p v-if="items && !items.length" class="muted">{{ empty }}</p>
  <ul v-else class="brief-list" :class="{ openable }" role="list" :aria-label="label" :aria-busy="!items || undefined">
    <template v-if="items">
      <li v-for="item in items" :key="item.id">
        <span v-if="item.provider" class="badge" role="img" :aria-label="providerLabel(item.provider)" :title="providerLabel(item.provider)"><Icon :name="`p-${item.provider}`" /></span>
        <span class="copy">
          <button v-if="openable" class="row-open" type="button" aria-haspopup="dialog" @click="$emit('open', item.id)">{{ item.name }}</button>
          <strong v-else :title="item.name">{{ item.name }}</strong>
          <span class="muted small">{{ item.time }}</span>
        </span>
      </li>
    </template>
    <template v-else>
      <li v-for="n in blanks" :key="n" aria-hidden="true">
        <span v-if="icons" class="badge" />
        <span class="copy"><strong><span class="dash-value wide" /></strong><span class="small"><span class="dash-value" /></span></span>
      </li>
    </template>
  </ul>
</template>

<style scoped>
.brief-list { display: grid; grid-template-columns: minmax(0, 1fr); margin: 0; padding: 0; list-style: none; }
li { display: flex; align-items: center; gap: 12px; min-width: 0; padding-block: 10px; }
li + li { border-top: 1px solid var(--line); }
li:first-child { padding-block-start: 0; }
li:last-child { padding-block-end: 0; }
.badge { display: grid; place-items: center; flex: none; width: 36px; height: 36px; border-radius: var(--radius); background: var(--hover); }
.badge .icon { width: 20px; height: 20px; }
.copy { display: grid; min-width: 0; }
.openable { grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr)); margin-block-start: -1px; }
.openable li { position: relative; padding: 10px var(--gutter); border-top: 1px solid var(--line); }
.openable li:has(.row-open):hover { background: var(--hover); }
.openable li:has(.row-open:active) { background: var(--pressed-bg); }
.copy > * { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
