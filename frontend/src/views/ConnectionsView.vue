<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import type { Connection } from '../api/api'
import ConnectionCard from '../dashboard/ConnectionCard.vue'
import ConnectionDialog from '../dashboard/ConnectionDialog.vue'
import { linkState } from '../dashboard/link-state'
import type { LinkTest } from '../dashboard/link-state'
import LoginCard from '../dashboard/LoginCard.vue'
import { errorText, PROVIDER_IDS, relative, useApi, usePoll } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import { press } from '../ui/usePress'
import '../dashboard/pages.css'
import { useProblem } from '../notifications/problems'

const api = useApi()
const { data: connections, error, restart } = usePoll((signal) => api.listConnections(signal))
// Health and route counts are extras: the page works without them.
const { data: overview, error: overviewError } = usePoll((signal) => api.getOverview(signal), 15_000)
const { data: updates, restart: reloadUpdates } = usePoll((signal) => api.getUpdates(signal), 5_000)
useProblem(error, restart, () => !!connections.value)

const tests = reactive<Record<string, LinkTest>>({})
const aborter = new AbortController()
onBeforeUnmount(() => aborter.abort())

const links = computed(() => connections.value?.map((connection) => {
  const provider = overview.value?.providers.find((item) => item.id === connection.id)
  const healthy = overview.value || overviewError.value ? provider?.healthy ?? null : undefined
  return { connection, updatesReady: updates.value?.ready, update: updates.value?.providers.find((item) => item.id === connection.id), routes: provider?.available, port: provider?.port, test: tests[connection.id], state: linkState(connection, healthy, tests[connection.id]) }
}))
const ready = computed(() => links.value?.filter((link) => link.state.tone === 'ok').length)
const testable = computed(() => connections.value?.filter((item) => item.has_key || !item.needs_key) ?? [])

async function run(id: string) {
  if (tests[id]?.busy) return
  tests[id] = { busy: true, ok: false, message: '' }
  const mine = tests[id]
  try {
    Object.assign(mine, await api.testConnection(id, aborter.signal))
  } catch (caught) {
    mine.message = errorText(caught)
  } finally {
    mine.busy = false
  }
  if (!mine.ok) throw new Error(mine.message)
}

const allButton = ref<HTMLButtonElement>()
async function runAll() {
  await press(allButton.value!, async () => {
    const results = await Promise.allSettled(testable.value.map((item) => run(item.id)))
    if (results.some((item) => item.status === 'rejected')) throw new Error()
  }, { lazy: true, loading: 'Testing', done: 'All passed', fail: 'Some failed' })
}

const checkButton = ref<HTMLButtonElement>()
const checkTitle = computed(() => `Check for updates${updates.value?.checked ? `, last checked ${relative(updates.value.checked)}` : ''}`)
const CHECK_TIMEOUT = 90_000
/** The server's updater does the check by itself, so this waits until the time of the last check changes. */
const check = () => press(checkButton.value!, async () => {
  const before = (await api.checkUpdates()).checked
  const end = Date.now() + CHECK_TIMEOUT
  while (updates.value?.checked === before || updates.value?.checked == null) {
    if (aborter.signal.aborted) return
    if (Date.now() > end) throw new Error('The server did not answer the check.')
    await new Promise((resolve) => setTimeout(resolve, 1000))
    await reloadUpdates()
  }
}, { lazy: true, tip: 'Checked' })

const editing = ref(false)
const target = ref<string>()
const edited = computed(() => connections.value?.find((item) => item.id === target.value))
function edit(connection: Connection) {
  target.value = connection.id
  editing.value = true
}
function saved() {
  delete tests[target.value!] // it tested the old values
  void restart()
}
</script>

<template>
  <div class="page dash">
    <h2 class="sr-only">Connections</h2>
    <section class="summary" aria-label="Providers">
      <div class="grow">
        <h3>Providers</h3>
        <p class="small muted">The gateways FreeRouter sends requests to. Each key counts as its own account: when one reaches its limit, the next one answers.</p>
      </div>
      <p class="ready" role="status"><template v-if="links"><strong>{{ ready }}</strong> <span class="muted">of {{ links.length }} ready</span></template><span v-else-if="!error" aria-hidden="true"><strong><span class="dash-value digits" /></strong> <span class="muted">of {{ PROVIDER_IDS.length }} ready</span></span></p>
      <button ref="checkButton" class="icon-button" type="button" aria-label="Check for updates" :title="checkTitle" :disabled="!updates?.ready" @click="check"><Icon name="refresh" /></button>
      <button ref="allButton" class="primary" type="button" :disabled="!testable.length" @click="runAll">Test all</button>
    </section>

    <p v-if="error && !connections" class="muted">Not loaded.</p>
    <div class="links">
      <div class="cards">
        <ConnectionCard v-for="link in links" :key="link.connection.id" v-bind="link" :run="() => run(link.connection.id)" :reload-updates="reloadUpdates" @edit="edit(link.connection)" />
        <template v-if="!links && !error">
          <div v-for="id in PROVIDER_IDS" :key="id" class="skeleton" />
        </template>
      </div>
      <p v-if="!links && !error" class="sr-only" role="status">Loading connections…</p>
    </div>
    <LoginCard />

    <ConnectionDialog v-model:open="editing" :connection="edited" @saved="saved" />
  </div>
</template>

<style scoped>
.summary { display: flex; align-items: center; flex-wrap: wrap; gap: 12px 16px; padding: var(--gutter); border-radius: var(--radius); background: var(--surface); }
.summary h3 { font-size: 15px; }
.summary .grow { flex: 1 1 260px; }
.ready { min-height: 1lh; font-variant-numeric: tabular-nums; }
.ready strong { font-size: 20px; }
.primary { min-width: 104px; }
/* Three, two or one per row; a card without a neighbour takes the whole row, so no row leaves a hole. */
.links { container-type: inline-size; }
.cards { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--gap); }
@container (min-width: 560px) and (max-width: 899px) {
  .cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .cards > :last-child:nth-child(odd) { grid-column: 1 / -1; }
}
@container (min-width: 900px) { .cards { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
.skeleton { min-height: 374px; border-radius: var(--radius); background: var(--surface); animation: freemodels-pulse 1.2s ease-in-out infinite; }
@media (max-width: 767px) { .ready { flex: 1; } .summary .grow { flex-basis: 100%; } .skeleton { min-height: 398px; } }
</style>
