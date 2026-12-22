// The /api contract of FreeRouter. FreeModels shapes follow the Python handlers.
import type { BenchmarkSnapshot, FreeModel, RouteCandidate } from '../lib/freemodels-types'

export type { BenchmarkResult, BenchmarkSnapshot, FreeModel, RouteCandidate } from '../lib/freemodels-types'

/** `setup`: the first admin password still has to be set. */
export interface AuthState { setup: boolean; signed_in: boolean }

/** Times are Unix seconds. */
export interface Client { id: string; name: string; created: number; last_used: number | null; rate?: number; expires?: number }
export interface ClientFields { name: string; rate?: number; expires_days?: number }
/** `token` is the key itself, only in the answer that creates it. */
export interface NewClient extends Client { token: string }

export interface Connection { id: string; label: string; url: string; default_url: string; needs_key: boolean; has_key: boolean }
/** No `key` keeps the saved one, "" removes it. */
export interface ConnectionFields { url: string; key?: string }
export interface ConnectionTest { ok: boolean; message: string }

export type DashboardKind = 'frame' | 'proxy' | 'link'
export interface OverviewProvider {
  id: string; label: string; dashboard: DashboardKind; port: number | null; connected: boolean
  healthy: boolean | null; available: number | null; disabled: number | null; cooled: number | null
}
export interface Overview {
  providers: OverviewProvider[]
  tiers: { id: string; label: string; available: boolean; routes: number | null }[]
  routes: { free: number | null; qualified: number | null; expired_assignments: number | null }
  recent: { success_rate: number | null; first_token_ms: number | null }
  recent_routes: { provider: string; model: string; last_used_at: number | null; success_rate: number | null; first_token_ms: number | null }[]
  cooldowns: { provider: string; model: string; until: number }[]
}

export interface FreeModelsChoices { models: FreeModel[]; tiers: FreeModel[] }
export interface FreeModels extends FreeModelsChoices {
  sources: { router: string; available: number; disabled: number }[]
  /** A FreeLLMAPI dashboard login is saved. */
  admin_login: boolean
  named_models: FreeModel[]
  strategy: string[]
  named_strategy: string[]
  expired_assignments: number
  candidates: RouteCandidate[]
}
export interface RouteEvidence { router: string; model_id: string; upstream_id: string; tier: string; free_verified_until: number }

export type BenchmarkRoute = Pick<RouteCandidate, 'router' | 'model_id' | 'upstream_id'>
export interface BenchmarkOptions { include_assumed?: boolean; allow_assumed_smart?: boolean; parallel?: number; routers?: string[] }
export interface BenchmarkCoverage { id: string; label: string; status: string; reasons: string[]; scheduled?: number; deferred?: number }
export interface BenchmarkPreview {
  preview_id: string
  eligible: RouteCandidate[]
  excluded: (RouteCandidate & { reason: string })[]
  coverage: BenchmarkCoverage[]
  full_sweep: boolean
  parallel: number
  deferred: number
  max_generation_requests: number
}

export interface Transport {
  getAuth(signal?: AbortSignal): Promise<AuthState>
  setup(code: string, password: string): Promise<void>
  login(password: string): Promise<void>
  logout(): Promise<void>

  listClients(signal?: AbortSignal): Promise<Client[]>
  createClient(fields: ClientFields): Promise<NewClient>
  deleteClient(id: string): Promise<void>

  listConnections(signal?: AbortSignal): Promise<Connection[]>
  saveConnection(id: string, fields: ConnectionFields): Promise<void>
  testConnection(id: string, signal?: AbortSignal): Promise<ConnectionTest>

  getOverview(signal?: AbortSignal): Promise<Overview>

  getFreeModels(includeDisabled?: boolean, signal?: AbortSignal): Promise<FreeModels>
  getFreeModelsChoices(signal?: AbortSignal): Promise<FreeModelsChoices>
  getFreeModelsAdmin(signal?: AbortSignal): Promise<{ admin_login: boolean }>
  putFreeModelsAdmin(email: string, password: string): Promise<{ admin_login: boolean }>
  enableFreeModelsRoute(router: string, modelId: string): Promise<{ result: 'enabled' | 'already enabled' }>
  putFreeModelsPinned(id: string, pinned: boolean): Promise<FreeModelsChoices>
  putFreeModelsEvidence(evidence: RouteEvidence): Promise<RouteCandidate>
  /** `maxRequests` null tests every route (full sweep). */
  previewFreeModelsBenchmark(routes: BenchmarkRoute[], maxRequests: number | null, timeoutSeconds: number, options?: BenchmarkOptions, signal?: AbortSignal): Promise<BenchmarkPreview>
  startFreeModelsBenchmark(previewId: string): Promise<{ id: string }>
  getFreeModelsBenchmark(id: string, signal?: AbortSignal): Promise<BenchmarkSnapshot>
  cancelFreeModelsBenchmark(id: string): Promise<BenchmarkSnapshot>
}
