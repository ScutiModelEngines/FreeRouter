<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { transportKey } from '../api/api'
import NamedModels from '../freemodels/NamedModels.vue'
import RoutingDialog from '../freemodels/RoutingDialog.vue'
import SmartTiers from '../freemodels/SmartTiers.vue'
import { useStatus } from '../freemodels/useStatus'
import { useProblem } from '../notifications/problems'

const api = inject(transportKey)!
const { data, error, loading, load, reload, retry } = useStatus(api)
useProblem(error, retry, () => !!data.value)
void load()

const dialog = ref<InstanceType<typeof RoutingDialog>>()
const tiers = computed(() => data.value?.tiers ?? [])
const named = computed(() => data.value?.named_models ?? [])
</script>

<template>
  <div class="page freemodels-card freemodels-status page-fit">
    <h2 class="sr-only">Models</h2>

    <SmartTiers :data="data" :error="error" :loading="loading" :reload="reload" @open="dialog?.open($event, 'tier')" />

    <NamedModels :models="named" :loaded="!!data" :loading="loading" @open="dialog?.open($event, 'named')" @changed="load()" />

    <RoutingDialog ref="dialog" :tiers="tiers" :named="named" :strategy="data?.strategy ?? []" :named-strategy="data?.named_strategy ?? []" />
  </div>
</template>

<style scoped>
/* .page is a grid with its own gap, so the panel's block margins would double it. */
.page > :deep(.named-grid) { margin: 0; }
@media (min-width: 768px) { .page > :deep(.named-grid) { flex: 1 0 auto; } }
</style>
