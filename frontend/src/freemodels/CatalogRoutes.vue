<script setup lang="ts">
import { computed } from 'vue'
import type { FreeModel, Movable, RouteCandidate } from '../api/api'
import { errorText } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import { press, pressOnly } from '../ui/usePress'
import { routerLabel, tierLabel } from './constants'
import type { RouteTests } from './useRouteTests'

/** The routes and merged names of one named model. Without `move` and `tests` the list is read-only. */
const props = defineProps<{ choice: FreeModel; move?: (what: Movable, to: string | null) => Promise<void>; tests?: RouteTests; withdraw?: (route: RouteCandidate) => Promise<void> }>()
const emit = defineEmits<{ choose: [what: Movable]; failed: [text: string] }>()
const routes = computed<RouteCandidate[]>(() => props.choice.routes ?? [])
const routeOf = ({ router, model_id }: RouteCandidate): Movable => ({ router, model_id })

function choose(what: Movable, event: Event) {
  pressOnly(event.currentTarget as HTMLElement)
  emit('choose', what)
}

async function undo(what: Movable, event: Event) {
  emit('failed', '')
  const result = await press(event.currentTarget as HTMLElement, () => props.move!(what, null), { lazy: true, tip: 'Moved back' })
  if (result && !result.ok) emit('failed', errorText(result.error))
}

async function stopFree(route: RouteCandidate, event: Event) {
  emit('failed', '')
  const result = await press(event.currentTarget as HTMLElement, () => props.withdraw!(route), { lazy: true, loading: 'Stopping', done: 'Stopped' })
  if (result && !result.ok) emit('failed', errorText(result.error))
}

const testable = computed(() => routes.value.filter((route) => route.upstream_id))

function test(list: RouteCandidate[], event: Event) {
  void press(event.currentTarget as HTMLElement, async () => {
    if (!await props.tests!.test(list)) throw new Error('Not every test passed')
  }, { lazy: true, tip: 'Passed', failTip: list.length > 1 ? 'Not every route passed' : 'Did not pass' })
}

async function testFree(route: RouteCandidate, event: Event) {
  if (props.tests!.testOf(route)?.state === 'waiting') return
  await press(event.currentTarget as HTMLElement, async () => {
    if (!await props.tests!.test([route], true)) throw new Error()
  }, { lazy: true, loading: 'Testing', done: 'Passed' })
}
</script>

<template>
  <section v-if="choice.merged?.length" class="routing-section">
    <div><h3>Merged models</h3><p class="routing-description">Their routes were moved here. Undo gives a model its own entry again.</p></div>
    <ul class="routing-catalog" role="list">
      <li v-for="model in choice.merged" :key="model.id">
        <div class="routing-route-name"><strong>{{ model.label }}</strong></div>
        <button v-if="move" type="button" class="icon-button" :aria-label="`Undo the merge: ${model.label}`" title="Undo the merge" @click="undo({ id: model.id }, $event)"><Icon name="retry" /></button>
      </li>
    </ul>
  </section>
  <section class="routing-section">
    <div class="catalog-head">
      <div><h3>Catalog routes</h3><p class="routing-description">Model IDs reported by connected providers.</p></div>
      <span class="catalog-actions">
        <button v-if="tests && testable.length > 1" type="button" class="icon-button" :aria-label="`Test all routes of ${tierLabel(choice)}`" title="Test all routes" @click="test(testable, $event)"><Icon name="benchmark" /></button>
        <button v-if="move && routes.length" type="button" class="icon-button" :aria-label="`Move all routes of ${tierLabel(choice)}`" title="Move all routes to another model"
          aria-haspopup="dialog" @click="choose({ id: choice.id }, $event)"><Icon name="move-all" /></button>
      </span>
    </div>
    <ul v-if="routes.length" class="routing-catalog" role="list">
      <li v-for="route in routes" :key="`${route.router} ${route.model_id}`">
        <div class="routing-route-name"><span class="routing-label">{{ routerLabel(route.router) }}</span><strong>{{ route.model_id }}</strong>
          <span v-if="tests?.testOf(route)" class="route-test" :data-state="tests.testOf(route)!.state" role="status">{{ tests.testOf(route)!.text }}{{ tests.testOf(route)!.needsTier && !route.tier ? ' Set a tier above to use it in Smart.' : '' }}</span>
          <span v-if="tests && route.upstream_id && route.pricing === 'unknown'" class="route-free">
            <button type="button" class="secondary" :disabled="!route.tier" @click="testFree(route, $event)">Test as free</button>
            <span class="route-test">{{ route.tier ? 'A pass lets Smart use it. If the provider charges for it, you pay.' : 'Set a tier above first.' }}</span>
          </span>
          <span v-if="withdraw && route.upstream_id && route.pricing === 'assumed'" class="route-free">
            <button type="button" class="secondary" @click="stopFree(route, $event)">Stop using as free</button>
            <span class="route-test">Its price is unknown. Smart uses it because you said it is free.</span>
          </span>
        </div>
        <span class="routing-label">{{ route.moved ? `Moved here · ${route.status}` : route.status }}</span>
        <span v-if="move" class="catalog-actions">
          <button v-if="tests && route.upstream_id" type="button" class="icon-button" :aria-label="`Test this route: ${route.model_id}`" title="Test this route" @click="test([route], $event)"><Icon name="benchmark" /></button>
          <button v-if="route.moved" type="button" class="icon-button" :aria-label="`Undo the move: ${route.model_id}`" title="Undo the move" @click="undo(routeOf(route), $event)"><Icon name="retry" /></button>
          <button type="button" class="icon-button" :aria-label="`Move to another model: ${route.model_id}`" title="Move to another model" aria-haspopup="dialog" @click="choose(routeOf(route), $event)"><Icon name="move" /></button>
        </span>
      </li>
    </ul>
    <p v-else class="routing-description">Not listed in available catalogs.</p>
  </section>
</template>

<style scoped>
.catalog-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding-inline-end: 12px; }
.routing-catalog li:has(.icon-button) { flex-wrap: nowrap; align-items: center; }
.routing-route-name { flex: 1; }
.routing-catalog li > .routing-label { flex: 0 1 auto; text-align: end; }
.catalog-actions { display: flex; flex: none; }
.route-free { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; margin-top: 4px; }
.route-test { color: var(--muted); font-size: 12px; }
.route-test[data-state=passed] { color: var(--positive); }
.route-test[data-state=failed] { color: var(--error); }
@media (max-width: 767px) {
  .routing-catalog li:has(.catalog-actions) { display: grid; grid-template-columns: minmax(0, 1fr) auto; }
  .routing-catalog li > .routing-label { grid-row: 2; text-align: start; }
  .catalog-actions { grid-area: 1 / 2 / span 2; }
}
</style>
