import { onUnmounted, reactive } from 'vue'
import type { BenchmarkOptions, BenchmarkResult, BenchmarkRoute, RouteCandidate, Transport } from '../api/api'
import { errorText } from '../dashboard/util'

const POLL_MS = 1000
const TIMEOUT_S = 60

/** `needsTier`: the route has no tier, so Smart cannot use it yet. */
export interface RouteTest { state: 'waiting' | 'passed' | 'failed'; text: string; needsTier?: boolean }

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
      tests.set(keyOf(route), { state: 'passed', text: `Test passed${time}.`, needsTier: result.benchmark_only })
    }
  }

  async function run(routes: RouteCandidate[], options: BenchmarkOptions) {
    const asked: BenchmarkRoute[] = routes.map(({ router, model_id, upstream_id }) => ({ router, model_id, upstream_id: upstream_id! }))
    const plan = await api.previewFreeModelsBenchmark(asked, null, TIMEOUT_S, options)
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

  /**
   * Resolves to whether every route passed. An assumed-free route may cost money: only those Smart already uses are
   * tested, unless `free` says that the user knows the routes are free. Smart may then use the ones that pass.
   */
  function test(routes: RouteCandidate[], free = false): Promise<boolean> {
    const asked = routes.filter((route) => tests.get(keyOf(route))?.state !== 'waiting')
    for (const route of asked) tests.set(keyOf(route), { state: 'waiting', text: 'Testing…' })
    const work = queue.then(async () => {
      try {
        if (free) await run(asked, { include_assumed: true, allow_assumed_smart: true })
        else for (const assumed of [false, true]) {
          const group = asked.filter((route) => !!route.assumed === assumed)
          if (group.length && !disposed) await run(group, { include_assumed: assumed })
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
