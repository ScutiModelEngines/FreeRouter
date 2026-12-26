<script setup lang="ts">
import { computed } from 'vue'
import type { FreeModel, RouteCandidate } from '../api/api'
import Icon from '../ui/Icon.vue'
import { routerLabel, TIER_LABELS, tierLabel } from './constants'
import { tierKey } from './tier-cards'

/** A smart tier has its own art; a named model gets a colour made from its id. */
const props = defineProps<{ choice: FreeModel; routes: RouteCandidate[] }>()

const own = computed(() => tierKey(props.choice) in TIER_LABELS ? tierKey(props.choice) : '')
const tier = computed(() => own.value || props.choice.tier || '')
const hue = computed(() => [...props.choice.id].reduce((sum, letter) => (sum * 31 + letter.charCodeAt(0)) % 360, 7))
const first = computed(() => props.routes[0])
const model = computed(() => first.value?.model_id.split('/').pop() ?? 'No qualified route')
</script>

<template>
  <button class="model-card" type="button" aria-haspopup="dialog" :data-available="choice.available ? '' : undefined">
    <span class="art" :data-art="own || 'model'" :style="{ '--hue': hue }" aria-hidden="true" />
    <span class="title"><strong :title="tierLabel(choice)">{{ tierLabel(choice) }}</strong><Icon :name="tier in TIER_LABELS ? `t-${tier}` : 'plug'" /></span>
    <span class="tier-status">{{ choice.available ? 'Ready' : 'Unavailable' }}</span>
    <span class="top">
      <span>{{ first ? 'Top qualified route' : 'Active routes' }}</span>
      <strong :title="first?.model_id">{{ model }}</strong>
      <span>{{ first ? routerLabel(first.router) : '—' }}</span>
    </span>
    <span class="foot"><span>{{ routes.length }} route{{ routes.length === 1 ? '' : 's' }}</span><span>Details ›</span></span>
  </button>
</template>

<style scoped>
/* A stronger muted colour than on a plain panel. */
.model-card { --muted: light-dark(#404040, #d0d0d0); position: relative; isolation: isolate; display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; min-width: 0; min-height: 190px; padding: 14px 12px 10px; border: 0; border-radius: 12px; background: var(--panel); color: var(--text); font-size: 12px; text-align: start; overflow: hidden; }
/* Larger than the card, so the blur shows no pale rim. */
.art { position: absolute; inset: -24px; z-index: -1; background: center / cover no-repeat; filter: blur(14px) saturate(1.3); transition: transform .6s cubic-bezier(.2, .8, .2, 1); }
.model-card:hover .art { transform: scale(1.6) translate(-14%, 8%); }
.model-card:hover .art::after { opacity: .82; }
.model-card:active .art { transform: scale(1.4) translate(-9%, 5%); }
/* Keeps the words readable over any art, in both themes. */
.art::after { content: ""; position: absolute; inset: 0; background: linear-gradient(light-dark(#ffffffc2, #101010b0), light-dark(#ffffffe6, #101010d1)); transition: opacity .6s; }
.art[data-art=light] { background-image: url(../assets/tiers/light.svg); }
.art[data-art=standard] { background-image: url(../assets/tiers/standard.svg); }
.art[data-art=heavy] { background-image: url(../assets/tiers/heavy.svg); }
.art[data-art=extreme] { background-image: url(../assets/tiers/extreme.svg); }
.art[data-art=model] { background-image: url(../assets/tiers/model.svg), linear-gradient(135deg, oklch(.4 .13 var(--hue)), oklch(.62 .17 calc(var(--hue) + 40))); }
.title { display: flex; align-items: center; gap: 8px; min-width: 0; font-size: 16px; }
.title .icon { flex: none; width: 17px; height: 17px; }
.model-card[data-available] .title .icon { color: var(--positive); }
.model-card strong, .top > * { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.top { display: grid; gap: 2px; min-width: 0; color: var(--muted); }
.top strong { color: var(--text); font-size: 13px; }
.foot { display: flex; justify-content: space-between; gap: 8px; padding-block-start: 10px; border-top: 1px solid var(--line); color: var(--accent); }
</style>
