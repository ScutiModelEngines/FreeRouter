<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import type { Overview } from '../api/api'
import DetailDialog from '../ui/DetailDialog.vue'
import BriefList from './BriefList.vue'
import { millis, percent, providerLabel, relative, when } from './util'

type Row = { provider: string; model: string } & Partial<Overview['recent_routes'][number] & Overview['cooldowns'][number]>

/** Without `overview` the rows are skeletons. */
const props = defineProps<{ kind: 'recent' | 'cooldowns'; overview?: Overview; limit: number; offset: number; blanks: number }>()

const recent = computed(() => props.kind === 'recent')
const rowId = (row: Row) => `${row.provider} ${row.model}`
const rows = computed<Row[] | undefined>(() =>
  (recent.value ? props.overview?.recent_routes : props.overview?.cooldowns)?.slice(props.offset, props.offset + props.limit))
const items = computed(() => rows.value?.map((row) =>
  ({ id: rowId(row), name: row.model, provider: row.provider, time: when(recent.value ? row.last_used_at : row.until) })))

const chosen = shallowRef<Row>()
const open = ref(false)
const facts = computed(() => {
  const row = chosen.value
  if (!row) return []
  return recent.value
    ? [['Last used', when(row.last_used_at)], ['Success', percent(row.success_rate)], ['First token', millis(row.first_token_ms)]]
    : [['Resets', when(row.until)], ['Time left', relative(row.until!)]]
})
function show(id: string) {
  chosen.value = rows.value?.find((row) => rowId(row) === id)
  open.value = !!chosen.value
}
</script>

<template>
  <div class="route-list" role="region" :aria-label="recent ? 'Recently used routes' : 'Active cooldowns'">
    <BriefList :label="recent ? 'Recently used routes' : 'Active cooldowns'" :empty="recent ? 'No route used yet.' : 'No active cooldowns.'" :items="items" icons openable :blanks="blanks" @open="show" />
  </div>
  <DetailDialog v-if="chosen" v-model:open="open" :title="chosen.model" :note="providerLabel(chosen.provider)">
    <template v-for="[name, value] in facts" :key="name"><dt>{{ name }}</dt><dd>{{ value }}</dd></template>
  </DetailDialog>
</template>

<style scoped>
.route-list { min-height: 56px; border-radius: var(--radius); background: var(--surface); overflow-y: auto; scrollbar-gutter: stable; }
.route-list > p { margin: 0; padding: var(--gutter); }
</style>
