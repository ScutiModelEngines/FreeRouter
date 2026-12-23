<script setup lang="ts">
import { computed, inject, nextTick, onUnmounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { transportKey } from '../api/api'
import type { FreeModels } from '../api/api'
import Icon from '../ui/Icon.vue'
import { press } from '../ui/usePress'
import { errorText, ROUTER_OPTIONS, routerLabel, routesKey, usableCandidates, type SelectedRoute } from './constants'
import { buildPreview, type PlanView } from './preview'
import RouteSelect from './RouteSelect.vue'
import RunResults from './RunResults.vue'
import RunSettings from './RunSettings.vue'
import { useBenchmarkRun } from './useBenchmarkRun'

const props = defineProps<{ step: string; data: FreeModels | null; loading: boolean; reload: () => Promise<void> }>()

const api = inject(transportKey)!
const router = useRouter()
const selected = reactive(new Map<string, SelectedRoute>())
/** Providers switched off here are skipped when no routes are picked by hand. */
const off = reactive(new Set<string>())
const plan = reactive({ message: '', error: '', view: null as PlanView | null, previewId: '', eligible: 0 })
/** The arrows of Continue to plan run one full pass, also when the pointer leaves early. */
const sliding = ref(false)
const settings = ref<InstanceType<typeof RunSettings>>()
const results = ref<InstanceType<typeof RunResults>>()
const previewButton = ref<HTMLButtonElement>()
const previewLabel = ref<HTMLSpanElement>()
const startButton = ref<HTMLButtonElement>()
const startLabel = ref<HTMLSpanElement>()
const cancelButton = ref<HTMLButtonElement>()
const cancelLabel = ref<HTMLSpanElement>()
const continueButton = ref<HTMLButtonElement>()
const continueLabel = ref<HTMLSpanElement>()
let controller: AbortController | undefined

const run = useBenchmarkRun(api, () => { void props.reload().catch(() => {}) })
const { snapshot, error: runError, running, cancelBusy } = run
defineExpose({ running, resume: run.resume })
const canStart = computed(() => Boolean(plan.previewId) && plan.eligible > 0 && !running.value)

function invalidate(message = '') {
  controller?.abort()
  const had = Boolean(plan.previewId)
  Object.assign(plan, { message: had ? message : '', error: '', view: null, previewId: '', eligible: 0 })
}

watch(() => props.data, () => {
  const keys = new Set(usableCandidates(props.data).map(routesKey))
  for (const key of [...selected.keys()]) if (!keys.has(key)) selected.delete(key)
  invalidate()
})
onUnmounted(() => controller?.abort())

async function preview() {
  if (previewButton.value!.dataset.pressing !== undefined) return
  plan.error = ''
  const limits = settings.value!.read()
  if ('error' in limits) {
    plan.error = limits.error
    return
  }
  const routes = [...selected.values()]
  const candidates = usableCandidates(props.data)
  const providers = ROUTER_OPTIONS.map(([router]) => router).filter((router) => candidates.some((row) => row.router === router))
  const sweep = providers.filter((router) => !off.has(router))
  if (!routes.length && providers.length && !sweep.length) {
    plan.error = 'Turn on at least one provider, or pick routes by hand.'
    return
  }
  const limited = !routes.length && sweep.length < providers.length
  // The server adds the Smart-ready routes only to a run without a cap.
  const scope = routes.length ? `Scope: ${routes.length} selected routes.`
    : `Scope: ${limited ? sweep.map(routerLabel).join(', ') : 'all providers'}${limits.cap === null ? '' : ' (routes not yet Smart-ready)'}.`
  invalidate()
  const own = controller = new AbortController()
  plan.message = 'Checking routes…'
  await press(previewButton.value!, async () => {
    try {
      const answer = await api.previewFreeModelsBenchmark(routes, limits.cap, limits.timeout, {
        parallel: limits.parallel, include_assumed: limits.assume, allow_assumed_smart: limits.smart, include_disabled: limits.disabled,
        ...(limited ? { routers: sweep } : {}),
      }, own.signal)
      if (own.signal.aborted) return
      Object.assign(plan, { message: '', view: buildPreview(answer, scope, running.value, limits.smart), previewId: answer.preview_id, eligible: answer.eligible?.length ?? 0 })
    } catch (failure) {
      if (own.signal.aborted) return
      plan.message = ''
      plan.error = errorText(failure)
      throw failure
    }
  }, { lazy: true, loading: 'Checking', done: 'Previewed', label: previewLabel.value })
}

async function start() {
  if (!canStart.value) return
  const previewId = plan.previewId
  const result = await press(startButton.value!, () => run.start(previewId),
    { lazy: true, loading: 'Starting', done: 'Started', label: startLabel.value })
  if (!result) return
  invalidate()
  if (!result.ok) plan.error = errorText(result.error)
  else {
    await router.push('/benchmark/results')
    await nextTick()
    results.value?.focus()
  }
}

async function cancel() {
  if (!running.value) return
  const result = await press(cancelButton.value!, run.cancel, { lazy: true, loading: 'Cancelling', done: 'Cancelled', label: cancelLabel.value })
  if (!result) return
  if (!result.ok) runError.value = errorText(result.error)
  else {
    await nextTick()
    results.value?.focus()
  }
}

async function resume() {
  const id = snapshot.value?.id
  if (!id) return
  const result = await press(continueButton.value!, () => run.resume(id), { lazy: true, loading: 'Continuing', done: 'Continued', label: continueLabel.value })
  if (!result) return
  if (!result.ok) runError.value = errorText(result.error)
  else {
    await nextTick()
    results.value?.focus()
  }
}
</script>

<template>
  <div class="bench-run">
    <section class="bench-panel" aria-labelledby="bench-setup-title" :hidden="step !== 'setup'">
      <header class="bench-head">
        <div>
          <h3 id="bench-setup-title">Providers and routes</h3>
          <p class="small muted">Choose which providers to test, or pick single routes.</p>
        </div>
        <RouterLink class="primary bench-continue" title="Continue to plan" :class="{ sliding }" to="/benchmark/plan" @pointerenter="sliding = true"
          @focus="sliding = true" @animationend="sliding = false" @animationcancel="sliding = false">
          <span class="bench-continue-label">Continue to plan</span>
          <span class="bench-arrows" aria-hidden="true"><Icon v-for="n in 3" :key="n" name="chevron" /></span>
        </RouterLink>
      </header>
      <RouteSelect :data="data" :loading="loading" :selected="selected" :off="off" :reload="reload" @changed="invalidate('Routes changed. Preview again before starting.')" />
    </section>
    <section class="bench-panel" aria-labelledby="bench-plan-title" :hidden="step !== 'plan'">
      <header class="bench-head">
        <div>
          <h3 id="bench-plan-title">Settings and routing plan</h3>
          <p class="small muted">Preview the plan, then start. Only verified-free routes are tested unless you allow more.</p>
        </div>
        <div class="bench-actions row wrap">
          <button ref="previewButton" class="secondary" type="button" @click="preview"><span ref="previewLabel">Preview routing plan</span></button>
          <button ref="startButton" class="primary" type="button" :disabled="!canStart"
            :title="canStart ? undefined : running ? 'A run is already active' : 'Preview the routing plan first'" @click="start"><span ref="startLabel">Start benchmark</span></button>
        </div>
      </header>
      <RunSettings ref="settings" @changed="invalidate" />
      <p class="small error" role="alert" :hidden="!plan.error">{{ plan.error }}</p>
      <p class="small muted" role="status" :hidden="!plan.message">{{ plan.message }}</p>
      <div v-if="plan.view" class="bench-plan">
        <h4>Routing plan</h4>
        <p role="status">{{ plan.view.headline }}</p>
        <p v-if="plan.view.warning" class="small error">{{ plan.view.warning }}</p>
        <p class="small muted">{{ plan.view.notes.join(' ') }}</p>
        <ul v-if="plan.view.coverage.length" class="bench-coverage small" aria-label="Tier coverage">
          <li v-for="tier in plan.view.coverage" :key="tier.id">
            <span class="dot" :class="{ ok: tier.status !== 'No eligible route' }" />
            <span><strong>{{ tier.label }}</strong> <span class="muted">{{ tier.status }}<template v-if="tier.status === 'No eligible route' && tier.reasons.length">. {{ tier.reasons.join(' ') }}</template></span></span>
          </li>
        </ul>
        <div v-if="plan.view.routes.length" class="table-wrap bench-table small" role="region" aria-label="Scheduled routes" tabindex="0">
          <table>
            <thead><tr><th scope="col">Provider</th><th scope="col">Model</th><th scope="col">Pricing</th><th scope="col">Use</th></tr></thead>
            <tbody>
              <tr v-for="(row, index) in plan.view.routes" :key="index">
                <td>{{ routerLabel(row.router) }}</td>
                <td>{{ row.model }}</td>
                <td>{{ row.pricing }}<template v-if="row.href"> · <a :href="row.href" target="_blank" rel="noopener noreferrer">OpenRouter pricing, {{ row.checked }}</a></template></td>
                <td>{{ row.use }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <details v-if="plan.view.excluded.length">
          <summary>Excluded routes ({{ plan.view.excluded.length }})</summary>
          <ul class="bench-reasons small muted">
            <li v-for="[reason, count] in plan.view.reasons" :key="reason">{{ count }} × {{ reason }}</li>
          </ul>
          <div class="table-wrap bench-table small" role="region" aria-label="Excluded routes" tabindex="0">
            <table>
              <thead><tr><th scope="col">Provider</th><th scope="col">Model</th><th scope="col">Reason</th></tr></thead>
              <tbody>
                <tr v-for="(row, index) in plan.view.excluded" :key="index">
                  <td>{{ routerLabel(row.router) }}</td><td>{{ row.model_id }}</td><td class="bench-note">{{ row.reason }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
      </div>
    </section>
    <RunResults ref="results" title="Live results" :hidden="step !== 'results'" :snapshot="snapshot" :waiting="running" :error="runError">
      <button v-if="!running && !cancelBusy && snapshot?.can_continue" ref="continueButton" class="primary" type="button"
        title="Test the remaining routes" @click="resume"><span ref="continueLabel">Continue run</span></button>
      <button ref="cancelButton" class="secondary error" type="button" :hidden="!running && !cancelBusy"
        :aria-busy="cancelBusy" @click="cancel"><span ref="cancelLabel">Cancel run</span></button>
      <template #empty>No run yet. Start one from <RouterLink to="/benchmark/plan">Plan</RouterLink>.</template>
    </RunResults>
  </div>
</template>
