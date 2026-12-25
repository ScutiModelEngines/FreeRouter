import { onUnmounted, reactive } from 'vue'
import type { BenchmarkResult, BenchmarkRoute, RouteCandidate, Transport } from '../api/api'
import { errorText } from '../dashboard/util'

const POLL_MS = 1000
const TIMEOUT_S = 60

export interface RouteTest { state: 'waiting' | 'passed' | 'failed'; text: string }

const keyOf = ({ router, model_id }: RouteCandidate) => `${router} ${model_id}`

/** Tests single routes with the benchmark. Only one benchmark runs at a time, so a later test waits for the earlier one. */
export function useRouteTests(api: Transport, reload: () => Promise<void>) {
  const tests = reactive(new Map<string, RouteTest>())
  let queue: Promise<unknown> = Promise.resolve()
  let disposed = false
  onUnmounted(() => { disposed = true })

  function show(result: BenchmarkResult) {
    const route = result as RouteCandidate & BenchmarkResult
    if (!result.passed) {
      tests.set(keyOf(route), { state: 'failed', text: `Test failed: ${result.error ?? 'no reason given.'}` })
    } else {
      const time = result.total_ms == null ? '' : ` in ${(result.total_ms / 1000).toFixed(1)} s`
      const next = result.benchmark_only ? ' Set a tier, then test again to use it in Smart.' : ''
      tests.set(keyOf(route), { state: 'passed', text: `Test passed${time}.${next}` })
    }
  }

  async function run(routes: RouteCandidate[], assumed: boolean) {
    const asked: BenchmarkRoute[] = routes.map(({ router, model_id, upstream_id }) => ({ router, model_id, upstream_id: upstream_id! }))
    // Assumed-free routes may cost money: only those Smart already uses are tested here.
    const plan = await api.previewFreeModelsBenchmark(asked, null, TIMEOUT_S, { include_assumed: assumed })
    for (const item of plan.excluded) {
      if (routes.some((route) => keyOf(route) === keyOf(item))) tests.set(keyOf(item), { state: 'failed', text: `Not tested: ${item.reason}` })
    }
    if (!plan.eligible.length) return
    const { id } = await api.startFreeModelsBenchmark(plan.preview_id)
    while (!disposed) {
      const snapshot = await api.getFreeModelsBenchmark(id)
      const done = snapshot.state !== 'running'
      for (const result of snapshot.results ?? []) if (done || !result.requeued) show(result)
      if (done) return
      await new Promise((resolve) => setTimeout(resolve, POLL_MS))
    }
  }

  /** Resolves to whether every route passed. */
  function test(routes: RouteCandidate[]): Promise<boolean> {
    const asked = routes.filter((route) => tests.get(keyOf(route))?.state !== 'waiting')
    for (const route of asked) tests.set(keyOf(route), { state: 'waiting', text: 'Testing…' })
    const work = queue.then(async () => {
      try {
        for (const assumed of [false, true]) {
          const group = asked.filter((route) => !!route.assumed === assumed)
          if (group.length && !disposed) await run(group, assumed)
        }
      } catch (caught) {
        fail(asked, `Not tested: ${errorText(caught)}`)
      }
      fail(asked, 'Not tested: the run stopped first.')
      if (!disposed) await reload()
      return asked.every((route) => tests.get(keyOf(route))?.state === 'passed')
    })
    queue = work.catch(() => {})
    return work
  }

  function fail(routes: RouteCandidate[], text: string) {
    for (const route of routes) if (tests.get(keyOf(route))?.state === 'waiting') tests.set(keyOf(route), { state: 'failed', text })
  }

  return { test, testOf: (route: RouteCandidate) => tests.get(keyOf(route)), clear: () => {
    for (const [key, item] of tests) if (item.state !== 'waiting') tests.delete(key)
  } }
}
export type RouteTests = ReturnType<typeof useRouteTests>
