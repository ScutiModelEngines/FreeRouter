<script setup lang="ts">
import { computed } from 'vue'
import type { MediaKind } from '../api/api'
import { providerLabel, when } from '../dashboard/util'
import type { RowAction } from '../ui/columns'
import DetailDialog from '../ui/DetailDialog.vue'
import { lastUse, modelName, stateOf } from './state'

const props = defineProps<{ kind: MediaKind; actions?: RowAction[] }>()
const open = defineModel<boolean>('open', { required: true })
const last = computed(() => lastUse(props.kind))
</script>

<template>
  <DetailDialog v-model:open="open" :title="kind.label" :note="kind.path" :actions="actions">
    <dt>Status</dt><dd>{{ stateOf(kind).text }}</dd>
    <dt>Model</dt><dd>{{ kind.current ? modelName(kind.current) : 'No model' }}</dd>
    <template v-if="kind.current"><dt>Provider</dt><dd>{{ providerLabel(kind.current.router) }}</dd><dt>Picked</dt><dd>{{ kind.chosen ? 'By you' : 'Automatically' }}</dd></template>
    <dt>To choose from</dt><dd>{{ kind.options }}</dd>
    <dt>Last use</dt><dd :title="when(kind.last?.at)">{{ last }}</dd>
    <template v-if="kind.last?.message"><dt>Message</dt><dd>{{ kind.last.message }}</dd></template>
  </DetailDialog>
</template>
