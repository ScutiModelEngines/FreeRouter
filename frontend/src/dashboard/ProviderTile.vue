<script setup lang="ts">
import type { OverviewProvider } from '../api/api'
import Icon from '../ui/Icon.vue'
import { count, health, providerLabel } from './util'

defineProps<{ id: string; provider?: OverviewProvider; loading: boolean }>()
</script>

<template>
  <RouterLink class="tile" :data-provider="id" :to="`/dashboard/${id}`" :aria-busy="loading || undefined">
    <span class="art" aria-hidden="true" />
    <span class="top">
      <span class="badge"><Icon :name="`p-${id}`" /></span>
      <span class="state">
        <span v-if="loading" class="dash-value wide" />
        <template v-else><span class="dot" :class="health(provider?.healthy ?? null).dot" aria-hidden="true" />{{ health(provider?.healthy ?? null).text }}</template>
      </span>
    </span>
    <span class="names">
      <strong>{{ providerLabel(id) }}</strong>
      <span v-if="loading" class="dash-value wide" />
      <span v-else>{{ provider ? provider.connected ? 'Connected' : 'Not connected' : 'No data' }}</span>
    </span>
    <dl>
      <div class="main"><dt>Usable routes</dt><dd :class="{ words: !loading && provider?.available == null }"><span v-if="loading" class="dash-value" /><template v-else>{{ count(provider?.available) }}</template></dd></div>
      <div><dt>Disabled</dt><dd><span v-if="loading" class="dash-value" /><template v-else>{{ count(provider?.disabled) }}</template></dd></div>
      <div><dt>Cooled</dt><dd><span v-if="loading" class="dash-value" /><template v-else>{{ count(provider?.cooled) }}</template></dd></div>
    </dl>
  </RouterLink>
</template>

<style scoped>
/* A picture card: the same dark art in both themes, so the text on it is always light. */
.tile { --art: linear-gradient(135deg, #1d2733, #42566b); --shade: #10161d; color-scheme: dark; position: relative; isolation: isolate; display: grid; grid-template-rows: auto 1fr auto; gap: 12px; min-width: 0; min-height: 212px; padding: 16px; border-radius: 14px; color: #fff; text-decoration: none; overflow: hidden; }
.tile[data-provider=freellmapi] { --art: url(../assets/providers/freellmapi.svg); --shade: #0b1b45; }
.tile[data-provider=omniroute] { --art: url(../assets/providers/omniroute.svg); --shade: #052a2c; }
.tile[data-provider=freeclaudecode] { --art: url(../assets/providers/freeclaudecode.svg); --shade: #4a1709; }
.art { position: absolute; inset: 0; z-index: -2; background: var(--art) right center / cover no-repeat; transition: transform .6s cubic-bezier(.2, .8, .2, 1); }
/* Keeps the words readable over the art. */
.tile::after { content: ""; position: absolute; inset: 0; z-index: -1; background: linear-gradient(90deg, var(--shade), transparent 72%), linear-gradient(0deg, var(--shade) 8%, transparent 62%); opacity: .9; }
.tile:hover .art { transform: scale(1.06); }
.tile:active .art { transform: scale(1.02); }
.tile:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
.top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.badge { display: grid; place-items: center; width: 40px; height: 40px; border-radius: 12px; background: #fff; color: var(--shade); }
.badge .icon { width: 22px; height: 22px; }
.state { display: inline-flex; align-items: center; gap: 8px; min-height: 26px; padding: 2px 12px; border-radius: 999px; background: #000000a6; font-size: 12px; font-weight: 600; }
.names { display: grid; align-content: start; gap: 2px; min-width: 0; color: #ffffffd9; }
.names strong { color: #fff; font-size: 20px; line-height: 1.2; letter-spacing: -.01em; overflow-wrap: anywhere; }
dl { display: flex; align-items: flex-end; gap: 20px; margin: 0; }
dl > div { display: flex; flex-direction: column-reverse; min-width: 0; }
.main { margin-inline-end: auto; }
dt { color: #ffffffd9; font-size: 12px; }
dd { margin: 0; font-size: 18px; font-weight: 650; line-height: 1.3; font-variant-numeric: tabular-nums; white-space: nowrap; }
.main dd { font-size: 44px; line-height: 1; letter-spacing: -.03em; }
dl dd.words { font-size: 20px; line-height: 1.3; letter-spacing: 0; }
.dash-value { background: #ffffff59; }
/* `.dash-tiles` is the container: too narrow for three numbers side by side. */
@media (min-width: 768px) {
  @container (max-width: 859px) {
    dl { flex-wrap: wrap; gap: 10px 20px; }
    .main { flex-basis: 100%; }
    .tile::after { background: linear-gradient(90deg, var(--shade), color-mix(in srgb, var(--shade) 30%, transparent)); }
  }
}
@media (max-width: 767px) {
  .tile { grid-template: auto auto / auto auto minmax(0, 1fr); align-items: center; gap: 8px 12px; min-height: 0; padding: 12px 14px; }
  .tile::after { background: linear-gradient(90deg, var(--shade) 30%, color-mix(in srgb, var(--shade) 55%, transparent)); }
  .top { display: contents; }
  .names { grid-area: 1 / 2 / auto / -1; }
  /* Leaves room for the number in the corner. */
  .names strong { padding-inline-end: 74px; font-size: min(17px, 4.8vw); }
  .state { grid-area: 2 / 1 / auto / 3; }
  dl { grid-area: 2 / 3; flex-wrap: wrap; justify-content: flex-end; gap: 2px 12px; }
  dl > div { flex-direction: row-reverse; align-items: baseline; gap: 4px; }
  dd { font-size: 14px; }
  .main { position: absolute; inset: 12px 14px auto auto; flex-direction: column-reverse; align-items: flex-end; gap: 0; margin: 0; }
  .main dd { font-size: 28px; }
}
</style>
