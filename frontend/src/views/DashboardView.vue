<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import BriefList from '../dashboard/BriefList.vue'
import DownWarning from '../dashboard/DownWarning.vue'
import PlaygroundCard from '../dashboard/PlaygroundCard.vue'
import ProviderTile from '../dashboard/ProviderTile.vue'
import { PROVIDER_IDS, useApi, usePoll, when } from '../dashboard/util'
import HomeModels from '../freemodels/HomeModels.vue'
import RoutingDialog from '../freemodels/RoutingDialog.vue'
import { useStatus } from '../freemodels/useStatus'
import CardCarousel from '../ui/CardCarousel.vue'
import Icon from '../ui/Icon.vue'
import { narrow } from '../ui/narrow'
import { portrait } from '../ui/portrait'
import { remembered } from '../ui/remembered'
import '../dashboard/pages.css'
import { useProblem } from '../notifications/problems'

const api = useApi()
const { data, error, restart } = usePoll(async (signal) => {
  const [overview, clients] = await Promise.all([api.getOverview(signal), api.listClients(signal)])
  return { overview, clients }
}, 15_000)
useProblem(error, restart, () => !!data.value)

const dialog = ref<InstanceType<typeof RoutingDialog>>()
const status = useStatus(api)
const { data: models, error: tierError, loading: tierLoading } = status
void status.load()
useProblem(tierError, status.retry, () => !!models.value)
// The full status is large, so it is read again only when the polled numbers of the tiers change.
watch(() => JSON.stringify(data.value?.overview.tiers), (_now, before) => { if (before) void status.load() })

const loading = computed(() => !data.value && !error.value)
const ids = computed(() => data.value?.overview.providers.map((provider) => provider.id) ?? PROVIDER_IDS)
const provider = (id: string) => data.value?.overview.providers.find((item) => item.id === id)
const down = computed(() => data.value?.overview.providers.filter((provider) => provider.down_since !== null) ?? [])
const lastDown = remembered('down', 0, () => data.value && down.value.length)
const recent = computed(() => (portrait.value ? 12 : 5))
const routeItem = (row: { provider: string; model: string }, time: number | null) =>
  ({ id: `${row.provider} ${row.model}`, name: row.model, provider: row.provider, time: when(time) })
const lists = computed(() => {
  const overview = data.value?.overview
  return [
    { title: 'Recently used routes', to: '/routes', empty: 'No route used yet.', items: overview?.recent_routes.slice(0, recent.value).map((row) => routeItem(row, row.last_used_at)) },
    { title: 'Active cooldowns', to: '/routes/cooldowns', empty: 'No active cooldowns.', items: overview?.cooldowns.slice(0, recent.value).map((row) => routeItem(row, row.until)) },
  ]
})
const keys = computed(() => data.value?.clients.map((client) => ({ id: client.id, name: client.name, time: when(client.last_used, 'Never used') })))
const blanks = remembered('dashboard', [5, 5, 1], () => data.value && [...lists.value.map((list) => list.items!.length), keys.value!.length]).map((rows) => Math.max(1, rows))
</script>

<template>
  <div class="page dash page-fit">
    <h2 class="sr-only">Providers</h2>
    <p v-if="loading" class="sr-only" role="status">Loading the dashboard…</p>
    <DownWarning v-if="down.length" :providers="down" />
    <div v-else-if="loading && lastDown" class="down-blanks" aria-hidden="true"><span v-for="n in lastDown" :key="n" /></div>
    <CardCarousel v-if="narrow" class="dash-carousel" label="Providers" :items="ids" :waiting="loading">
      <template #default="{ item }"><ProviderTile :id="item" :loading="loading" :provider="provider(item)" /></template>
    </CardCarousel>
    <div v-else class="dash-tiles">
      <div class="dash-grid">
        <ProviderTile v-for="id in ids" :id="id" :key="id" :loading="loading" :provider="provider(id)" />
      </div>
    </div>
    <PlaygroundCard />
    <div class="freemodels-card freemodels-status">
      <HomeModels :data="models" :loading="tierLoading" @open="(choice, kind) => dialog?.open(choice, kind)" />
    </div>
    <div class="dash-panels fit-rest">
      <section v-for="(list, index) in lists" :key="list.to" class="connections-card">
        <div class="dash-head">
          <h3>{{ list.title }}</h3>
          <RouterLink class="icon-button" :to="list.to" :aria-label="`Show all: ${list.title}`" title="Show all"><Icon name="chevron" /></RouterLink>
        </div>
        <BriefList v-if="data || loading" :label="list.title" :empty="list.empty" :items="list.items" :blanks="blanks[index]" icons />
        <p v-else class="muted">No data</p>
      </section>
      <section class="connections-card keys">
        <div class="dash-head">
          <h3>Client keys</h3>
          <RouterLink class="icon-button" to="/keys" aria-label="Show all: Client keys" title="Show all"><Icon name="chevron" /></RouterLink>
        </div>
        <BriefList v-if="data || loading" label="Client keys" empty="No client keys yet." :items="keys" :blanks="blanks[2]" />
        <p v-else class="muted">No data</p>
      </section>
    </div>
    <RoutingDialog ref="dialog" :tiers="models?.tiers ?? []" :named="models?.named_models ?? []" :strategy="models?.strategy ?? []" :named-strategy="models?.named_strategy ?? []" />
  </div>
</template>

<style scoped>
.down-blanks { display: grid; gap: 8px; }
.down-blanks span { height: 44px; border-radius: var(--radius); background: var(--surface); animation: freemodels-pulse 1.2s ease-in-out infinite; }
/* The warning has two lines there. */
@media (max-width: 767px) { .down-blanks span { height: 67px; } }
@media (min-width: 768px) {
  .dash-panels { grid-template-columns: repeat(3, minmax(0, 1fr)); grid-template-rows: minmax(0, 1fr); align-items: stretch; }
  .page-fit > .dash-panels.fit-rest { flex-basis: 200px; min-height: 200px; }
  .dash-panels > section { display: flex; flex-direction: column; min-height: 0; }
  .dash-panels :deep(.brief-list) { flex: 1; min-height: 0; align-content: start; overflow-y: auto; scrollbar-gutter: stable; }
}
@media (min-width: 768px) and (orientation: portrait) {
  .dash-panels { grid-template-columns: repeat(2, minmax(0, 1fr)); grid-template-rows: minmax(0, 2fr) minmax(0, 1fr); }
  .keys { grid-column: 1 / -1; }
}
</style>
