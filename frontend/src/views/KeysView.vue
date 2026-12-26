<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import type { Client, NewClient } from '../api/api'
import ConfirmDialog from '../dashboard/ConfirmDialog.vue'
import KeyCard from '../dashboard/KeyCard.vue'
import KeyFormDialog from '../dashboard/KeyFormDialog.vue'
import KeyTokenDialog from '../dashboard/KeyTokenDialog.vue'
import SetupDialog from '../dashboard/SetupDialog.vue'
import { useApi, usePoll } from '../dashboard/util'
import CopyButton from '../ui/CopyButton.vue'
import Icon from '../ui/Icon.vue'
import { remembered } from '../ui/remembered'
import TabList from '../ui/TabList.vue'
import '../dashboard/pages.css'
import { useProblem } from '../notifications/problems'

const api = useApi()
const { data: clients, error, restart } = usePoll((signal) => api.listClients(signal))
useProblem(error, restart, () => !!clients.value)
const blanks = remembered('keys', 2, () => clients.value?.length)
const editing = ref(false)
const rotating = ref(false)
const revoking = ref(false)
const target = ref<Client>()
/** A new key, held only until its dialog closes. */
const token = ref('')
// The page's own address, so it also holds behind a proxy path.
const root = new URL('.', document.baseURI).href.replace(/\/$/, '')
const APIS = [{ id: 'anthropic', label: 'Anthropic' }, { id: 'openai', label: 'OpenAI' }]
const id = useId()
const format = ref('anthropic')
const openai = computed(() => format.value === 'openai')
const examples = ref(false)
const address = computed(() => openai.value ? `${root}/v1` : root)
const header = computed(() => openai.value ? 'Authorization: Bearer' : 'x-api-key')

function edit(client?: Client) {
  target.value = client
  editing.value = true
}
function askRotate(client: Client) {
  target.value = client
  rotating.value = true
}
function askRevoke(client: Client) {
  target.value = client
  revoking.value = true
}
function made(key: NewClient) {
  token.value = key.token
  void restart()
}
async function rotate() {
  made(await api.rotateClient(target.value!.id))
}
async function revoke() {
  await api.deleteClient(target.value!.id)
  void restart()
}
</script>

<template>
  <div class="page dash">
    <h2 class="sr-only">Client keys</h2>
    <section class="connect" aria-label="Connect an app">
      <div class="intro">
        <h3>Connect an app</h3>
        <p class="small muted">Pick the API your app speaks, then give it this address and one of the keys below.</p>
      </div>
      <div class="tools">
        <TabList v-model="format" label="API format" :panel="id" :tabs="APIS" />
        <button class="icon-button" type="button" aria-haspopup="dialog" aria-label="Setup examples" title="Setup examples" @click="examples = true"><Icon name="code" /></button>
      </div>
      <div :id="id" class="values" role="tabpanel" :aria-labelledby="`${id}-${format}`">
        <div class="value">
          <span class="small muted">Base address</span>
          <div class="box"><code>{{ address }}</code><CopyButton label="Copy base address" :get-text="() => address" /></div>
        </div>
        <div class="value">
          <span class="small muted">Key header</span>
          <div class="box"><code>{{ header }}</code><CopyButton label="Copy key header" :get-text="() => header" /></div>
        </div>
      </div>
    </section>

    <p v-if="error && !clients" class="muted">Not loaded.</p>
    <div class="cards">
      <button class="new" type="button" aria-haspopup="dialog" @click="edit()">
        <span class="plus"><Icon name="plus" /></span>
        <strong>New key</strong>
        <span class="small muted">{{ clients && !clients.length ? 'No keys yet. Create the first one.' : 'One key per app, so you can revoke it alone.' }}</span>
      </button>
      <KeyCard v-for="client in clients" :key="client.id" :client="client" @edit="edit(client)" @rotate="askRotate(client)" @revoke="askRevoke(client)" />
      <template v-if="!clients && !error">
        <div v-for="index in blanks" :key="index" class="skeleton" />
        <p class="sr-only" role="status">Loading keys…</p>
      </template>
    </div>

    <KeyFormDialog v-model:open="editing" :client="target" @created="made" @saved="restart()" />
    <ConfirmDialog v-model:open="rotating" title="Rotate this key?" action="Rotate" :work="rotate">
      “{{ target?.name }}” gets a new key, and the old one stops working at once. Its name, limit and history stay{{ target?.expires ? ', and its lifetime starts again' : '' }}.
    </ConfirmDialog>
    <ConfirmDialog v-model:open="revoking" title="Revoke this key?" action="Revoke" :work="revoke">
      “{{ target?.name }}” stops working at once. This cannot be undone.
    </ConfirmDialog>
    <KeyTokenDialog :token="token" @done="token = ''" />
    <SetupDialog v-model:open="examples" :root="root" :openai="openai" />
  </div>
</template>

<style scoped>
.connect, .values { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; align-items: start; }
.values { grid-column: 1 / -1; }
.connect { padding: var(--gutter); border-radius: var(--radius); background: var(--surface); }
.intro, .value { display: grid; gap: 4px; min-width: 0; }
.intro h3 { font-size: 15px; }
.tools { display: flex; align-items: center; justify-content: flex-end; gap: 8px; min-width: 0; }
.box { position: relative; min-width: 0; border-radius: var(--radius); background: var(--panel); }
.box code { display: block; padding: 8px 40px 8px 12px; overflow-wrap: anywhere; }
.box :deep(.icon-button) { top: calc(50% - 14px); width: 28px; height: 28px; }
.box :deep(.icon-button)::after { content: ""; position: absolute; inset: -6px; }

.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 320px), 1fr)); grid-auto-rows: minmax(188px, auto); gap: var(--gap); }
.new { display: grid; place-content: center; justify-items: center; gap: 4px; padding: 16px; background: var(--surface); }
.new:hover:not(:disabled) { background: var(--hover); }
.new strong { font-size: 15px; }
.plus { display: grid; place-items: center; width: 40px; height: 40px; margin-block-end: 6px; border-radius: 50%; background: var(--primary); color: var(--primary-ink); transition: transform .2s cubic-bezier(.2, .8, .3, 1.4); }
.new:hover .plus { transform: rotate(90deg); }
.skeleton { border-radius: var(--radius); background: var(--surface); animation: freemodels-pulse 1.2s ease-in-out infinite; }
@media (max-width: 767px) { .connect, .values { grid-template-columns: minmax(0, 1fr); } .tools > :first-child { flex: 1; } }
@media (max-width: 767px) { .cards { grid-auto-rows: auto; } .new { min-height: 150px; } .skeleton { min-height: 190px; } }
</style>
