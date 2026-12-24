<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import DetailDialog from '../ui/DetailDialog.vue'
import Icon from '../ui/Icon.vue'
import type { Bar } from './format'

const props = defineProps<{ bars: Bar[]; /** The value of a full bar, when the highest row is on another page. */ top?: number; /** What the number is, in the details. */ measure?: string }>()
const full = computed(() => props.top || Math.max(...props.bars.map((bar) => bar.value), 0) || 1)

const chosen = shallowRef<Bar>()
const open = ref(false)
function show(bar: Bar) {
  chosen.value = bar
  open.value = true
}
</script>

<template>
  <ul class="bar-list">
    <li v-for="(bar, index) in bars" :key="index">
      <span class="bar-icon"><Icon :name="bar.icon" /></span>
      <span class="bar-text">
        <button class="row-open bar-name" type="button" aria-haspopup="dialog" @click="show(bar)">{{ bar.name }}</button>
        <span v-if="bar.note" class="small muted bar-note" :title="bar.note">{{ bar.note }}</span>
      </span>
      <span class="bar-track"><i :style="{ width: `${bar.value / full * 100}%` }" /></span>
      <strong class="number">{{ bar.text }}</strong>
    </li>
  </ul>
  <DetailDialog v-if="chosen" v-model:open="open" :title="chosen.name">
    <dt>{{ measure ?? 'Value' }}</dt><dd>{{ chosen.text }}</dd>
    <template v-if="chosen.note"><dt>Details</dt><dd>{{ chosen.note }}</dd></template>
  </DetailDialog>
</template>
