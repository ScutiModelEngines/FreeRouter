<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import TabList from '../ui/TabList.vue'
import ChartPanel from './ChartPanel.vue'
import TimeChart from './TimeChart.vue'
import { tableOf } from './format'
import type { StatTab } from './format'

const props = defineProps<{ title: string; icon: string; note?: string; tabs: StatTab[]; names: { ticks: string[]; labels: string[] }; first?: string }>()
const id = useId()
const at = ref('0')
const tab = computed(() => props.tabs[Number(at.value)] ?? props.tabs[0])
const several = computed(() => tab.value.series.length > 1)
</script>

<template>
  <ChartPanel class="stats" :panel="tabs.length > 1 ? { id, 'aria-labelledby': `${id}-${at}` } : undefined" :title="title" :icon="icon" :note="note" :legend="several ? tab.series : undefined" :line="tab.kind === 'lines'" :empty="tab.empty"
    :table="tableOf(first ?? 'Time', names.labels, tab.series, tab.format)">
    <template #actions>
      <TabList v-if="tabs.length > 1" v-model="at" :label="`${title}: shown number`" :panel="id" :tabs="tabs.map(({ label }, index) => ({ id: String(index), label }))" />
    </template>
    <template #aside>
      <dl class="stat-tiles">
        <div v-for="tile in tab.tiles" :key="tile.label">
          <dt>{{ tile.label }}</dt>
          <dd>{{ tile.value }} <span v-if="tile.change" class="stat-change" title="Compared with the same length of time before">{{ tile.change }}</span></dd>
          <dd class="stat-detail">{{ tile.detail }}</dd>
          <dd v-if="tile.bar" class="stat-bar" aria-hidden="true">
            <i v-if="tile.bar.share" :style="{ flexGrow: tile.bar.share, background: tile.bar.color }" /><i v-if="tile.bar.share < 1" :style="{ flexGrow: 1 - tile.bar.share, background: tile.bar.rest }" />
          </dd>
        </div>
      </dl>
    </template>
    <TimeChart :label="`${tab.label} over time`" :kind="tab.kind" :series="tab.series" v-bind="names" :format="tab.format" :top="tab.top" />
  </ChartPanel>
</template>
