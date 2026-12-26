// The demo transport of ?fake=1: no server calls; changes last until the page reloads.
import { fakeAnalysis } from './fake-analysis'
import { fakeBackups } from './fake-backups'
import * as demo from './fake-data'
import { fakeMedia } from './fake-media'
import { fakeMoves } from './fake-moves'
import { fakeRecords } from './fake-sessions'
import { ApiError } from './http'
import { benchmarkProgress } from '../lib/freemodels-ui'
import type { BenchmarkResult, BenchmarkRoute, BenchmarkSnapshot, FreeModels, FreeModelsChoices, RouteCandidate, Transport } from './types'

const copy = <T>(value: T): T => structuredClone(value)

export function fakeTransport(): Transport {
  let signedIn = true
  let adminLogin = false
  let count = 0
  let clients = copy(demo.clients)
  let notifications = copy(demo.notifications)
  const connections = copy(demo.connections)
  const updates = copy(demo.updates)
  const candidates = copy(demo.candidates)
  const tiers = copy(demo.tiers)
  const named = copy(demo.named)
  const moves = fakeMoves(named)
  const ownTiers = new Map<string, string | null | undefined>()
  const previews = new Map<string, BenchmarkRoute[]>()
  const runs = new Map<string, { snapshot: BenchmarkSnapshot; left: BenchmarkRoute[]; results: BenchmarkResult[] }>()
  const yesterday = Math.floor(Date.now() / 1000) - 86400
  const past: BenchmarkResult[] = candidates.map(({ router, model_id, upstream_id }, index) => ({
    router, model_id, upstream_id, passed: index > 0, tool_call: true, tool_result: index > 0, tasks: index ? 3 : null, attempts: index ? 3 : 2,
    first_ms: 510, total_ms: 1900, error: index ? null : 'Demo: the tool result was not used.',
  }))
  runs.set('bench_demo0', {
    left: [], results: past,
    snapshot: { id: 'bench_demo0', state: 'completed', attempted: past.reduce((sum, item) => sum + (item.attempts ?? 0), 0), planned_routes: past.length, started_at: yesterday, finished_at: yesterday + 95, resume_at: null, results: past },
  })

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
    sources: [{ router: 'freellmapi', available: 12, disabled: 3 }, { router: 'freeclaudecode', available: 4, disabled: 0 }],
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
  const connection = (id: string) => find(connections.find((item) => item.id === id), 'Unknown provider.')
  const run = (id: string) => find(runs.get(id), 'Unknown benchmark.')
  const activeRun = () => [...runs.values()].find(({ snapshot }) => snapshot.state === 'running')

  return {
    ...fakeRecords(),
    ...fakeBackups(),

    async getAnalysis(range, _signal, full) { return fakeAnalysis(range, full) },

    ...fakeMedia(),

    async chat(_model, messages, onText, onProgress, signal) {
      const question = messages[messages.length - 1].content
      const failed = [{ router: 'freellmapi', model_id: 'demo/slow-1', outcome: 'timeout', ms: 17000 }]
      const route = { router: 'omniroute', model_id: 'demo/chat-1:free' }
      onProgress({ route, failed })
      for (const word of `Demo answer to message ${Math.ceil(messages.length / 2)}: ${question}`.split(/(?<= )/)) {
        await new Promise((resolve) => setTimeout(resolve, 60))
        signal?.throwIfAborted()
        if (question === 'fail') {
          onProgress({ route: null, failed: [...failed, { ...route, outcome: 'rate_limited', ms: 400 }] })
          throw new ApiError('Demo: no route answered.', 503)
        }
        onText(word)
      }
    },

    async getAuth() { return { setup: false, signed_in: signedIn } },
    async setup() { signedIn = true },
    async login() { signedIn = true },
    async logout() { signedIn = false },

    async listClients() { return copy(clients) },
    async createClient(fields) {
      const created = Math.floor(Date.now() / 1000)
      const client = {
        id: `demo-new-${++count}`, name: fields.name, created, last_used: null, rate: fields.rate ?? undefined,
        expires: fields.expires_days ? created + fields.expires_days * 86400 : undefined,
      }
      clients = [...clients, client]
      return { ...client, token: 'fr_DEMO-NOT-A-REAL-KEY' }
    },
    async updateClient(id, { name, rate, expires_days }) {
      const old = clients.find((client) => client.id === id)!
      const client = {
        ...old, name: name ?? old.name, rate: rate === undefined ? old.rate : rate ?? undefined,
        expires: expires_days === undefined ? old.expires : expires_days ? Math.floor(Date.now() / 1000) + expires_days * 86400 : undefined,
      }
      clients = clients.map((item) => item.id === id ? client : item)
      return copy(client)
    },
    async rotateClient(id) {
      const old = clients.find((client) => client.id === id)!
      const created = Math.floor(Date.now() / 1000)
      const client = { ...old, created, last_used: null, expires: old.expires && created + old.expires - old.created }
      clients = clients.map((item) => item.id === id ? client : item)
      return { ...client, token: 'fr_DEMO-NOT-A-REAL-KEY-ROTATED' }
    },
    async deleteClient(id) { clients = clients.filter((client) => client.id !== id) },

    async listConnections() { return copy(connections) },
    async saveConnection(id, fields) {
      connection(id).url = fields.url
    },
    async addAccount(id, { name }) {
      const row = connection(id)
      row.accounts.push({ id: `a${Date.now()}`, name: name || `Account ${row.accounts.length + 1}`, resting: 0 })
      row.has_key = true
    },
    async removeAccount(id, accountId) {
      const row = connection(id)
      row.accounts = row.accounts.filter((item) => item.id !== accountId)
      row.has_key = row.accounts.length > 0
    },
    async testConnection(id) {
      if (id === 'omniroute') return { ok: false, message: 'Demo: the provider did not answer.' }
      const ok = connection(id).has_key
      return { ok, message: ok ? 'Demo: connected.' : 'Demo: no key is saved.' }
    },

    async getUpdates() { return copy(updates) },
    async checkUpdates() {
      setTimeout(() => { updates.checked = Date.now() / 1000 }, 1500)
      return copy(updates)
    },
    async installUpdate(id) {
      const row = find(updates.providers.find((item) => item.id === id), 'Unknown provider.')
      row.state = 'waiting'
      setTimeout(() => { row.state = 'updating' }, 3000)
      setTimeout(() => Object.assign(row, { state: 'idle', current: row.latest, newer: false, failed: false, note: '' }), 9000)
      return copy(updates)
    },
    async setAutoUpdate(id, auto) {
      find(updates.providers.find((item) => item.id === id), 'Unknown provider.').auto = auto
      return copy(updates)
    },

    async getOverview() { return copy(demo.overview) },

    async getNotifications() { return { notifications: copy(notifications) } },
    async putNotifications(at, clear) {
      notifications = clear ? notifications.filter((item) => item.at > at) : notifications.map((item) => ({ ...item, unread: item.unread && item.at > at }))
    },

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
    async moveFreeModels(what, to) { return moves.move(what, to), choices() },
    async putFreeModelsTier(id, tier) {
      const model = find(named.find((item) => item.id === id), 'Choose a named FreeModels model.')
      if (!ownTiers.has(id)) ownTiers.set(id, model.tier)
      Object.assign(model, { chosen_tier: tier, tier: tier ?? ownTiers.get(id) })
      for (const route of model.routes ?? []) {
        route.tier = model.tier
        if (route.pricing === 'unknown') route.status = tier ? 'Price not confirmed' : 'Needs a tier'
      }
      return choices()
    },
    async putFreeModelsEvidence(evidence) {
      const row: RouteCandidate = find(candidates.find((item) => item.router === evidence.router && item.model_id === evidence.model_id), 'The route was not found.')
      Object.assign(row, { tier: evidence.tier, free_verified: true, free_verified_until: evidence.free_verified_until, assignment_expired: false })
      return copy(row)
    },
    async withdrawFreeModelsRoute({ router, model_id }) {
      const route = find(named.flatMap((model) => model.routes ?? []).find((item) => item.router === router && item.model_id === model_id), 'The route was not found.')
      Object.assign(route, { pricing: 'unknown', assumed: false, status: 'Price not confirmed' })
    },
    async renewFreeModelsEvidence() {
      const rows = candidates.filter((row) => row.assignment_expired)
      for (const row of rows) Object.assign(row, { free_verified: true, assignment_expired: false })
      return { renewed: rows.length }
    },
    async previewFreeModelsBenchmark(routes, maxRequests, _timeout, options) {
      const asked = routes.length ? routes : candidates.filter((row) => options?.routers?.includes(row.router) ?? true)
      const off = (route: BenchmarkRoute) => !options?.include_disabled
        && candidates.some((row) => row.router === route.router && row.model_id === route.model_id && row.available === false)
      const all = asked.filter((route) => !off(route))
      const eligible = maxRequests === null ? all : all.slice(0, Math.floor(maxRequests / 3))
      const preview = `demo-benchmark-${++count}`
      if (options?.allow_assumed_smart) for (const model of named) for (const route of model.routes ?? []) {
        if (route.pricing === 'unknown' && eligible.some((item) => item.router === route.router && item.model_id === route.model_id)) Object.assign(route, { pricing: 'assumed', assumed: true, status: 'Ready' })
      }
      previews.set(preview, copy(eligible.map(({ router, model_id, upstream_id }) => ({ router, model_id, upstream_id }))))
      return {
        preview_id: preview,
        eligible: copy(previews.get(preview)!),
        excluded: [{ router: 'omniroute', model_id: 'demo/delta', upstream_id: 'demo', reason: 'Route is paid.' },
          ...asked.filter(off).map(({ router, model_id, upstream_id }) => ({ router, model_id, upstream_id, reason: 'Disabled in its service.' }))],
        coverage: [...tiers.map(({ id, label, available }) => ({ id, label, reasons: [], status: available ? 'Ready' : 'No eligible route' })), ...copy(demo.coverage)],
        full_sweep: maxRequests === null,
        parallel: options?.parallel ?? 4,
        deferred: all.length - eligible.length,
        max_generation_requests: eligible.length * (maxRequests === null ? 6 : 3),
      }
    },
    async startFreeModelsBenchmark(previewId) {
      const routes = find(previews.get(previewId), 'The preview is expired or unknown.')
      previews.delete(previewId)
      if (activeRun()) throw new ApiError('A FreeModels benchmark is already running.', 409)
      const id = `bench_demo${++count}`
      const results: BenchmarkResult[] = []
      runs.set(id, {
        left: [...routes], results,
        snapshot: { id, state: 'running', attempted: 0, max_requests: routes.length * 3, parallel: 4, planned_routes: routes.length, started_at: Math.floor(Date.now() / 1000), finished_at: null, resume_at: null, results },
      })
      return { id }
    },
    async listFreeModelsBenchmarks() {
      return [...runs.values()].filter(({ snapshot }) => snapshot.state !== 'running').reverse().map(({ snapshot }) => {
        const { tested, passed, failed } = benchmarkProgress(snapshot)
        return {
          id: snapshot.id!, state: snapshot.state!, started_at: snapshot.started_at!, finished_at: snapshot.finished_at ?? snapshot.started_at!,
          planned_routes: snapshot.planned_routes ?? 0, attempted: snapshot.attempted ?? 0, tested, passed, failed,
          can_continue: snapshot.can_continue ?? false,
        }
      })
    },
    async getActiveFreeModelsBenchmark() {
      return copy(activeRun()?.snapshot ?? null)
    },
    // Each poll finishes one route.
    async getFreeModelsBenchmark(id) {
      const { snapshot, left, results } = run(id)
      const route = snapshot.state === 'running' ? left.shift() : undefined
      if (route) {
        const passed = results.length % 3 !== 2
        results.push({
          ...route, passed, tool_call: passed, tool_result: passed, tasks: passed ? 3 : null, attempts: passed ? 3 : 1, first_ms: passed ? 420 : null,
          total_ms: passed ? 1300 : null, cooldown_until: null, error: passed ? null : 'Demo: no tool call.',
        })
        snapshot.attempted = results.reduce((sum, item) => sum + (item.attempts ?? 0), 0)
      }
      if (snapshot.state === 'running' && !left.length) Object.assign(snapshot, { state: 'completed', finished_at: Math.floor(Date.now() / 1000) })
      return copy(snapshot)
    },
    async cancelFreeModelsBenchmark(id) {
      const { snapshot, left } = run(id)
      if (snapshot.state === 'running') Object.assign(snapshot, { state: 'cancelled', can_continue: left.length > 0, finished_at: Math.floor(Date.now() / 1000) })
      return copy(snapshot)
    },
    async continueFreeModelsBenchmark(id) {
      const { snapshot } = run(id)
      if (!snapshot.can_continue) throw new ApiError('This benchmark cannot be continued.', 409)
      Object.assign(snapshot, { state: 'running', can_continue: false, finished_at: null })
      return copy(snapshot)
    },
  }
}
