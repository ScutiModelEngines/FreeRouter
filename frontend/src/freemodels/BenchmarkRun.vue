<script setup lang="ts">
import { computed, inject, nextTick, onUnmounted, reactive, ref, watch } from 'vue'
import { transportKey } from '../api/api'
import type { FreeModels } from '../api/api'
import { press } from '../ui/usePress'
import { errorText, ROUTER_OPTIONS, routerLabel, routesKey, usableCandidates, type SelectedRoute } from './constants'
import { buildPreview, type PlanView } from './preview'
import RunResults from './RunResults.vue'
import RunSettings from './RunSettings.vue'
import { useBenchmarkRun } from './useBenchmarkRun'

const props = defineProps<{ data: FreeModels | null; reload: (includeDisabled?: boolean) => Promise<void> }>()

const api = inject(transportKey)!
const selected = reactive(new Map<string, SelectedRoute>())
/** Providers switched off here are skipped when no routes are picked by hand. */
const off = reactive(new Set<string>())
const plan = reactive({ message: '', error: '', view: null as PlanView | null, previewId: '', eligible: 0 })
const settings = ref<InstanceType<typeof RunSettings>>()
const results = ref<InstanceType<typeof RunResults>>()
const previewButton = ref<HTMLButtonElement>()
const previewLabel = ref<HTMLSpanElement>()
const startButton = ref<HTMLButtonElement>()
const startLabel = ref<HTMLSpanElement>()
const cancelButton = ref<HTMLButtonElement>()
const cancelLabel = ref<HTMLSpanElement>()
let controller: AbortController | undefined

const run = useBenchmarkRun(api, () => { void props.reload().catch(() => {}) })
const { snapshot, error: runError, running, cancelBusy } = run
const canStart = computed(() => Boolean(plan.previewId) && plan.eligible > 0 && !running.value)

function invalidate(message = '') {
  controller?.abort()
  const had = Boolean(plan.previewId)
  Object.assign(plan, { message: had ? message : '', error: '', view: null, previewId: '', eligible: 0 })
}

watch(() => props.data, () => {
  const keys = new Set(usableCandidates(props.data).filter((row) => row.available !== false).map(routesKey))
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
  const scope = routes.length ? `Scope: ${routes.length} selected routes.`
    : limited ? `Scope: ${sweep.map(routerLabel).join(', ')} (routes not yet Smart-ready).`
      : 'Scope: all providers (routes not yet Smart-ready).'
  invalidate()
  const own = controller = new AbortController()
  plan.message = 'Checking routes…'
  await press(previewButton.value!, async () => {
    try {
      const answer = await api.previewFreeModelsBenchmark(routes, limits.cap, limits.timeout, {
        parallel: limits.parallel, include_assumed: limits.assume, allow_assumed_smart: limits.smart,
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
    // Start is hidden during a run; the focus and the view move to its progress.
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
</script>

<template>
  <section class="bench-panel" aria-labelledby="bench-run-title">
    <header class="bench-head">
      <div>
        <h3 id="bench-run-title">Run a benchmark</h3>
        <p class="small muted">Preview the plan, then start. Only verified-free routes are tested unless you allow more.</p>
      </div>
      <div class="bench-actions row wrap">
        <button ref="previewButton" class="secondary" type="button" @click="preview"><span ref="previewLabel">Preview routing plan</span></button>
        <button ref="startButton" class="primary" type="button" :hidden="running || cancelBusy" :disabled="!canStart"
          :title="canStart ? undefined : 'Preview the routing plan first'" @click="start"><span ref="startLabel">Start benchmark</span></button>
        <button ref="cancelButton" class="secondary error" type="button" :hidden="!running && !cancelBusy"
          :aria-busy="cancelBusy" @click="cancel"><span ref="cancelLabel">Cancel run</span></button>
      </div>
    </header>
    <RunSettings ref="settings" :data="data" :selected="selected" :off="off" :reload="reload" @changed="invalidate" />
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
  <RunResults ref="results" :snapshot="snapshot" :waiting="running" :error="runError" />
</template>
