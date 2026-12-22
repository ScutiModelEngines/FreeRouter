// The demo transport of ?fake=1: no server calls; changes last until the page reloads.
import * as demo from './fake-data'
import { fakeRecords } from './fake-sessions'
import { ApiError } from './http'
import type { BenchmarkResult, BenchmarkRoute, BenchmarkSnapshot, FreeModels, FreeModelsChoices, RouteCandidate, Transport } from './types'

const copy = <T>(value: T): T => structuredClone(value)

export function fakeTransport(): Transport {
  let signedIn = true
  let adminLogin = false
  let count = 0
  let clients = copy(demo.clients)
  const connections = copy(demo.connections)
  const candidates = copy(demo.candidates)
  const tiers = copy(demo.tiers)
  const named = copy(demo.named)
  const previews = new Map<string, BenchmarkRoute[]>()
  const runs = new Map<string, { snapshot: BenchmarkSnapshot; left: BenchmarkRoute[]; results: BenchmarkResult[] }>()

  const choices = (): FreeModelsChoices => copy({
    tiers: tiers.map(({ routes: _, ...tier }) => tier),
    models: [
      ...tiers.map(({ routes: _, ...tier }) => ({ ...tier, tier: tier.id.slice('freemodels-'.length), pinned: false, group: 0 })),
      ...named.map(({ routes: _, smart_routes: __, strategy: ___, ...model }) => model),
    ],
  })
  const state = (): FreeModels => copy({
    ...choices(),
    tiers,
    sources: [{ router: 'freellmapi', available: 12, disabled: 3 }, { router: 'opencode', available: 5, disabled: 0 }],
    admin_login: adminLogin,
    named_models: named,
    strategy: demo.strategy,
    named_strategy: demo.strategy,
    expired_assignments: candidates.filter((row) => row.assignment_expired).length,
    candidates,
  })
  const find = <T>(value: T | undefined, message: string): T => {
    if (value === undefined) throw new ApiError(message, 404)
    return value
  }
  const run = (id: string) => find(runs.get(id), 'Unknown benchmark.')

  return {
    ...fakeRecords(),

    async getAuth() { return { setup: false, signed_in: signedIn } },
    async setup() { signedIn = true },
    async login() { signedIn = true },
    async logout() { signedIn = false },

    async listClients() { return copy(clients) },
    async createClient(fields) {
      const created = Math.floor(Date.now() / 1000)
      const client = {
        id: `demo-new-${++count}`, name: fields.name, created, last_used: null, rate: fields.rate,
        expires: fields.expires_days ? created + fields.expires_days * 86400 : undefined,
      }
      clients = [...clients, client]
      return { ...client, token: 'fr_DEMO-NOT-A-REAL-KEY' }
    },
    async deleteClient(id) { clients = clients.filter((client) => client.id !== id) },

    async listConnections() { return copy(connections) },
    async saveConnection(id, fields) {
      const row = find(connections.find((item) => item.id === id), 'Unknown provider.')
      row.url = fields.url
      if (fields.key !== undefined) row.has_key = fields.key !== ''
    },
    async testConnection(id) {
      if (id === 'omniroute') return { ok: false, message: 'Demo: the provider did not answer.' }
      const ok = find(connections.find((item) => item.id === id), 'Unknown provider.').has_key
      return { ok, message: ok ? 'Demo: connected.' : 'Demo: no key is saved.' }
    },

    async getOverview() { return copy(demo.overview) },

    async getFreeModels() { return state() },
    async getFreeModelsChoices() { return choices() },
    async getFreeModelsAdmin() { return { admin_login: adminLogin } },
    async putFreeModelsAdmin() {
      adminLogin = true
      return { admin_login: true }
    },
    async enableFreeModelsRoute() { return { result: 'enabled' } },
    async putFreeModelsPinned(id, pinned) {
      const model = named.find((item) => item.id === id)
      if (pinned && named.filter((item) => item.pinned).length >= 20) throw new ApiError('Only 20 models can be pinned. Unpin one first.', 400)
      if (model) Object.assign(model, { pinned, group: pinned ? 1 : 2 })
      return choices()
    },
    async putFreeModelsEvidence(evidence) {
      const row: RouteCandidate = find(candidates.find((item) => item.router === evidence.router && item.model_id === evidence.model_id), 'The route was not found.')
      Object.assign(row, { tier: evidence.tier, free_verified: true, free_verified_until: evidence.free_verified_until, assignment_expired: false })
      return copy(row)
    },
    async previewFreeModelsBenchmark(routes, maxRequests, _timeout, options) {
      const all = routes.length ? routes : candidates.map(({ router, model_id, upstream_id }) => ({ router, model_id, upstream_id }))
      const eligible = maxRequests === null ? all : all.slice(0, Math.floor(maxRequests / 2))
      const preview = `demo-benchmark-${++count}`
      previews.set(preview, copy(eligible.map(({ router, model_id, upstream_id }) => ({ router, model_id, upstream_id }))))
      return {
        preview_id: preview,
        eligible: copy(previews.get(preview)!),
        excluded: [{ router: 'omniroute', model_id: 'demo/delta', upstream_id: 'demo', reason: 'Route is paid.' }],
        coverage: tiers.map(({ id, label, available }) => ({ id, label, reasons: [], status: available ? 'Ready' : 'No eligible route' })),
        full_sweep: maxRequests === null,
        parallel: options?.parallel ?? 4,
        deferred: all.length - eligible.length,
        max_generation_requests: eligible.length * (maxRequests === null ? 4 : 2),
      }
    },
    async startFreeModelsBenchmark(previewId) {
      const routes = find(previews.get(previewId), 'The preview is expired or unknown.')
      previews.delete(previewId)
      const id = `bench_demo${++count}`
      const results: BenchmarkResult[] = []
      runs.set(id, {
        left: [...routes], results,
        snapshot: { id, state: 'running', attempted: 0, max_requests: routes.length * 2, parallel: 4, planned_routes: routes.length, resume_at: null, results },
      })
      return { id }
    },
    // Each poll finishes one route.
    async getFreeModelsBenchmark(id) {
      const { snapshot, left, results } = run(id)
      const route = snapshot.state === 'running' ? left.shift() : undefined
      if (route) {
        const passed = results.length % 3 !== 2
        results.push({
          ...route, passed, tool_call: passed, tool_result: passed, attempts: 2, first_ms: passed ? 420 : null,
          total_ms: passed ? 1300 : null, cooldown_until: null, error: passed ? null : 'Demo: no tool call.',
        })
        snapshot.attempted = results.length * 2
      }
      if (snapshot.state === 'running' && !left.length) snapshot.state = 'completed'
      return copy(snapshot)
    },
    async cancelFreeModelsBenchmark(id) {
      const { snapshot } = run(id)
      if (snapshot.state === 'running') snapshot.state = 'cancelled'
      return copy(snapshot)
    },
  }
}
