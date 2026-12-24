<script setup lang="ts">
import { computed } from 'vue'
import type { AnalysisData } from '../api/api'
import Icon from '../ui/Icon.vue'
import BarList from './BarList.vue'
import ChartPanel from './ChartPanel.vue'
import { LISTS } from './list-info'
import type { ListKind } from './list-info'
import { barsOf } from './lists'
import type { Names } from './lists'

/** The first rows of a list, with a way to the page that has them all. */
const props = defineProps<{ kind: ListKind; data: AnalysisData; names: Names }>()
const info = computed(() => LISTS[props.kind])
const bars = computed(() => barsOf(props.kind, props.data, props.names))
const total = computed(() => props.data.counts[props.kind])
</script>

<template>
  <ChartPanel :title="info.title" :icon="info.icon" :note="info.note" :empty="!bars.length">
    <template #actions>
      <RouterLink v-if="total > bars.length" class="icon-button" :to="info.path" :aria-label="`Show all ${total}: ${info.title}`" :title="`Show all ${total}`"><Icon name="chevron" /></RouterLink>
    </template>
    <BarList :bars="bars" :measure="info.measure" />
  </ChartPanel>
</template>
