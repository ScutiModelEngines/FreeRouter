<script setup lang="ts">
import { computed, inject, nextTick, onUnmounted, reactive, ref, watch } from 'vue'
import { transportKey } from '../api/api'
import type { FreeModels } from '../api/api'
import { press } from '../ui/usePress'
import { errorText, ROUTER_OPTIONS, routerLabel, routesKey, usableCandidates, type SelectedRoute } from './constants'
import { buildPreview, type PreviewItem } from './preview'
import RunResults from './RunResults.vue'
import RunSettings from './RunSettings.vue'
import { useBenchmarkRun } from './useBenchmarkRun'

const props = defineProps<{ data: FreeModels | null; reload: (includeDisabled?: boolean) => Promise<void> }>()

const api = inject(transportKey)!
const selected = reactive(new Map<string, SelectedRoute>())
/** Providers switched off here are skipped when no routes are picked by hand. */
const off = reactive(new Set<string>())
const plan = reactive({ summary: '', error: '', items: [] as PreviewItem[], previewId: '', eligible: 0 })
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
  Object.assign(plan, { summary: had ? message : '', error: '', items: [], previewId: '', eligible: 0 })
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
  plan.summary = 'Checking routes…'
  await press(previewButton.value!, async () => {
    try {
      const answer = await api.previewFreeModelsBenchmark(routes, limits.cap, limits.timeout, {
        parallel: limits.parallel, include_assumed: limits.assume, allow_assumed_smart: limits.smart,
        ...(limited ? { routers: sweep } : {}),
      }, own.signal)
      if (own.signal.aborted) return
      Object.assign(plan, buildPreview(answer, scope, running.value), { previewId: answer.preview_id, eligible: answer.eligible?.length ?? 0 })
    } catch (failure) {
      if (own.signal.aborted) return
      plan.summary = ''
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
  <div class="freemodels-run">
    <div class="freemodels-benchmark-grid">
      <RunSettings ref="settings" :data="data" :selected="selected" :off="off" :reload="reload" @changed="invalidate" />
      <div class="freemodels-benchmark-column">
        <section class="freemodels-benchmark-card">
          <h3>Routing plan</h3>
          <div class="connections-actions row">
            <button ref="previewButton" class="connections-button secondary" type="button" @click="preview"><span ref="previewLabel">Preview routing plan</span></button>
            <button ref="startButton" class="connections-button primary" type="button" :disabled="!canStart" @click="start"><span ref="startLabel">Start benchmark</span></button>
            <button ref="cancelButton" class="connections-button secondary error" type="button" :disabled="!running"
              :aria-busy="cancelBusy" @click="cancel"><span ref="cancelLabel">Cancel run</span></button>
          </div>
          <p class="small error result-note" role="alert" :hidden="!plan.error">{{ plan.error }}</p>
          <p class="small muted" role="status" :hidden="!plan.summary">{{ plan.summary }}</p>
          <p class="freemodels-benchmark-empty plan-empty">Preview your routing plan to see scheduled models and request budget.</p>
          <ul class="freemodels-preview-list small" :hidden="!plan.items.length" tabindex="0" aria-label="Routing plan routes">
            <li v-for="(item, index) in plan.items" :key="index" :class="{ muted: item.kind === 'text' && item.muted }">
              <details v-if="item.kind === 'excluded'">
                <summary>{{ item.heading }}</summary>
                <p class="muted">{{ item.summary }}</p>
                <ul class="freemodels-excluded-list" tabindex="0" aria-label="Excluded routes">
                  <li v-for="(row, rowIndex) in item.rows" :key="rowIndex">{{ row }}</li>
                </ul>
              </details>
              <template v-else-if="item.kind === 'route'">{{ item.text }}<template v-if="item.href"> · <a :href="item.href" target="_blank" rel="noopener noreferrer">{{ item.linkLabel }}</a></template></template>
              <template v-else>{{ item.text }}</template>
            </li>
          </ul>
        </section>
        <RunResults ref="results" :snapshot="snapshot" :waiting="running" :error="runError" />
      </div>
    </div>
  </div>
</template>
