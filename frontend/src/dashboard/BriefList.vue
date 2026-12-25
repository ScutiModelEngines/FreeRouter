<script setup lang="ts">
import BriefRowContent from '../ui/BriefRowContent.vue'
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
        <BriefRowContent :icon="item.provider ? `p-${item.provider}` : undefined" :badge-label="item.provider ? providerLabel(item.provider) : undefined">
          <button v-if="openable" class="row-open" type="button" aria-haspopup="dialog" @click="$emit('open', item.id)">{{ item.name }}</button>
          <strong v-else :title="item.name">{{ item.name }}</strong>
          <span class="muted small">{{ item.time }}</span>
        </BriefRowContent>
      </li>
    </template>
    <template v-else>
      <li v-for="n in blanks" :key="n" aria-hidden="true">
        <BriefRowContent :badge="icons"><strong><span class="dash-value wide" /></strong><span class="small"><span class="dash-value" /></span></BriefRowContent>
      </li>
    </template>
  </ul>
</template>

<style scoped>
.brief-list { display: grid; grid-template-columns: minmax(0, 1fr); margin: 0; padding: 0; list-style: none; }
li { min-width: 0; padding-block: 10px; }
li + li { border-top: 1px solid var(--line); }
li:first-child { padding-block-start: 0; }
li:last-child { padding-block-end: 0; }
.openable li { position: relative; padding: 10px var(--gutter); }
.openable li:has(.row-open):hover { background: var(--hover); }
.openable li:has(.row-open:active) { background: var(--pressed-bg); }
</style>
