<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import ClientTable from '../dashboard/ClientTable.vue'
import DownWarning from '../dashboard/DownWarning.vue'
import ProviderTile from '../dashboard/ProviderTile.vue'
import RouteTable from '../dashboard/RouteTable.vue'
import { PROVIDER_IDS, useApi, usePoll } from '../dashboard/util'
import RoutingDialog from '../freemodels/RoutingDialog.vue'
import SmartTiers from '../freemodels/SmartTiers.vue'
import { useStatus } from '../freemodels/useStatus'
import Icon from '../ui/Icon.vue'
import '../dashboard/pages.css'
import RetryButton from '../ui/RetryButton.vue'

const api = useApi()
const { data, error, restart } = usePoll(async (signal) => {
  const [overview, clients] = await Promise.all([api.getOverview(signal), api.listClients(signal)])
  return { overview, clients }
}, 15_000)

const dialog = ref<InstanceType<typeof RoutingDialog>>()
const status = useStatus(api)
const { data: models, error: tierError, loading: tierLoading, reload } = status
void status.load()
// The full status is large, so it is read again only when the polled numbers of the tiers change.
watch(() => JSON.stringify(data.value?.overview.tiers), (_now, before) => { if (before) void status.load() })

const loading = computed(() => !data.value && !error.value)
const ids = computed(() => data.value?.overview.providers.map((provider) => provider.id) ?? PROVIDER_IDS)
const down = computed(() => data.value?.overview.providers.filter((provider) => provider.down_since !== null) ?? [])
const RECENT = 5
const LISTS = [
  { kind: 'recent', title: 'Recently used routes', to: '/routes' },
  { kind: 'cooldowns', title: 'Active cooldowns', to: '/routes/cooldowns' },
] as const
</script>

<template>
  <div class="page dash">
    <h2 class="sr-only">Providers</h2>
    <!-- Out of the flow, so a failed refresh moves nothing. -->
    <p class="dash-notice float small" role="status">
      <template v-if="error">{{ data ? 'Refresh failed, showing older data.' : '' }} {{ error }}</template>
      <span v-else-if="loading" class="sr-only">Loading the dashboard…</span>
    </p>
    <div v-if="error && !data"><RetryButton :retry="restart" /></div>
    <DownWarning v-if="down.length" :providers="down" />
    <div class="dash-tiles">
      <div class="dash-grid">
        <ProviderTile v-for="id in ids" :id="id" :key="id" :loading="loading" :provider="data?.overview.providers.find((item) => item.id === id)" />
      </div>
    </div>
    <div class="freemodels-card freemodels-status">
      <SmartTiers :data="models" :error="tierError" :loading="tierLoading" :reload="reload" @open="dialog?.open($event, 'tier')" />
      <p v-if="tierError" class="small error result-note" role="alert">{{ tierError }}</p>
    </div>
    <div class="dash-panels">
      <section v-for="list in LISTS" :key="list.kind" class="connections-card">
        <div class="dash-head">
          <h3>{{ list.title }}</h3>
          <RouterLink class="icon-button" :to="list.to" :aria-label="`Show all: ${list.title}`" title="Show all"><Icon name="chevron" /></RouterLink>
        </div>
        <RouteTable v-if="data || loading" :kind="list.kind" :overview="data?.overview" :limit="RECENT" />
        <p v-else class="muted">No data</p>
      </section>
    </div>
    <section class="connections-card">
      <h3>Client keys</h3>
      <ClientTable v-if="data" :clients="data.clients" />
      <span v-else-if="loading" class="dash-value wide" />
      <p v-else class="muted">No data</p>
    </section>
    <RoutingDialog ref="dialog" :tiers="models?.tiers ?? []" :named="[]" :strategy="models?.strategy ?? []" :named-strategy="[]" />
  </div>
</template>
