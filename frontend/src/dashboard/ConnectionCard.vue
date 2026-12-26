<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Connection, ProviderUpdate } from '../api/api'
import Icon from '../ui/Icon.vue'
import { press } from '../ui/usePress'
import type { LinkState, LinkTest } from './link-state'
import ProviderUpdateRow from './ProviderUpdateRow.vue'
import { count } from './util'

const props = defineProps<{ connection: Connection; state: LinkState; test?: LinkTest; routes?: number | null; port?: number; run: () => Promise<void>; updatesReady?: boolean; update?: ProviderUpdate; reloadUpdates: () => Promise<boolean> }>()
const emit = defineEmits<{ edit: [] }>()

// Service names inside the Docker stack have no dot.
const internal = computed(() => /^https?:\/\/[^./]+(\/|$)/.test(props.connection.url))

const button = ref<HTMLButtonElement>()
const keyText = computed(() => {
  const { accounts, has_key, needs_key } = props.connection
  if (accounts.length > 1) return `${accounts.length} accounts`
  return has_key ? 'Saved' : needs_key ? 'Not saved' : 'Not needed'
})
const start = () => press(button.value!, props.run, { lazy: true, tip: 'Connected' })
</script>

<template>
  <article class="link-card" :data-tone="state.tone">
    <div class="wire" aria-hidden="true">
      <span class="end"><Icon name="routes" /></span>
      <span class="line"><span class="pulse" /><Icon v-if="state.tone === 'fail'" name="close" /></span>
      <span class="end far"><Icon :name="`p-${connection.id}`" /></span>
    </div>
    <header>
      <div class="titles">
        <h3>{{ connection.label }}</h3>
        <p class="small state" role="status"><span class="dot" />{{ state.text }}</p>
      </div>
      <button ref="button" class="icon-button" type="button" :aria-label="`Test ${connection.label}`" title="Test" @click="start"><Icon name="pulse" /></button>
      <button class="icon-button" type="button" aria-haspopup="dialog" :aria-label="`Edit ${connection.label}`" title="Edit" @click="emit('edit')"><Icon name="edit" /></button>
    </header>
    <dl>
      <div class="wide"><dt>{{ internal ? 'Internal address' : 'Address' }}</dt><dd class="mono" :title="connection.url">{{ connection.url || 'Not set' }}</dd></div>
      <div><dt>Server port</dt><dd>{{ count(port) }}</dd></div>
      <div><dt>{{ connection.accounts.length > 1 ? 'Keys' : 'Key' }}</dt><dd>{{ keyText }}</dd></div>
      <div><dt>Usable routes</dt><dd>{{ count(routes) }}</dd></div>
    </dl>
    <p class="small message" :class="{ error: test && !test.busy && !test.ok }">{{ test && !test.busy ? test.message : test ? 'Asking for the model list.' : state.text === 'Needs a key' ? 'Save a key before you test.' : 'Not tested since this page opened.' }}</p>
    <ProviderUpdateRow :label="connection.label" :ready="updatesReady" :update="update" :restart="reloadUpdates" />
  </article>
</template>

<style scoped>
.link-card { --tone: var(--muted); display: grid; gap: 16px; align-content: start; min-width: 0; min-height: 374px; padding: var(--gutter); border-radius: var(--radius); background: var(--surface); }
.link-card[data-tone=ok] { --tone: var(--positive); }
.link-card[data-tone=busy] { --tone: var(--accent); }
.link-card[data-tone=fail] { --tone: var(--error); }

.wire { display: flex; align-items: center; gap: 8px; }
.end { display: grid; place-items: center; width: 32px; height: 32px; flex: none; border-radius: var(--radius); background: var(--hover); color: var(--muted); }
.far { width: 44px; height: 44px; background: color-mix(in srgb, var(--tone) 14%, transparent); color: var(--tone); transition: background-color .2s, color .2s; }
.far .icon { width: 22px; height: 22px; }
.line { position: relative; flex: 1; height: 16px; overflow: hidden; }
.line::before { content: ""; position: absolute; inset: 7px 0 auto; border-top: 2px solid var(--tone); transition: border-color .2s; }
[data-tone=idle] .line::before { border-top-style: dashed; opacity: .6; }
[data-tone=busy] .line::before { opacity: .3; }
.line .icon { position: absolute; inset: 0 auto auto calc(50% - 14px); width: 28px; height: 16px; background: var(--surface); color: var(--tone); }
.pulse { position: absolute; top: 7px; left: -30%; width: 30%; height: 2px; border-radius: var(--radius); background: var(--tone); opacity: 0; }
[data-tone=busy] .pulse { opacity: 1; animation: travel 1.1s ease-in-out infinite; }
@keyframes travel { to { transform: translateX(434%); } }

header { display: flex; align-items: center; gap: 2px; min-width: 0; }
.titles { flex: 1; min-width: 0; }
h3 { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 15px; }
.state { display: flex; align-items: center; gap: 6px; color: var(--tone); }
.dot { width: 6px; height: 6px; background: var(--tone); }
dl { display: grid; grid-template-columns: repeat(3, minmax(0, auto)); gap: 12px; margin: 0; }
.wide { grid-column: 1 / -1; }
dt { color: var(--muted); font-size: 12px; }
dd { margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; font-variant-numeric: tabular-nums; }
.mono { font-weight: 400; }
/* Room for two lines, so a longer answer does not move the cards. */
.message { min-height: calc(2lh + 13px); padding-block-start: 12px; border-top: 1px solid var(--line); color: var(--muted); overflow-wrap: anywhere; }
.message.error { color: var(--error); }
header > .icon-button:last-child { margin-inline-end: var(--icon-edge); }
@media (max-width: 767px) { .link-card { min-height: 398px; } }
</style>
