// The /api contract of FreeRouter. FreeModels shapes follow the Python handlers.
import type { BenchmarkSnapshot, FreeModel, Movable, RouteCandidate } from '../lib/freemodels-types'

export type { BenchmarkResult, BenchmarkSnapshot, FreeModel, Movable, RouteCandidate } from '../lib/freemodels-types'

/** `setup`: the first admin password still has to be set. */
export interface AuthState { setup: boolean; signed_in: boolean }

/** Times are Unix seconds. */
export interface Client { id: string; name: string; created: number; last_used: number | null; rate?: number; expires?: number }
/** null: no limit, or never. */
export interface ClientChanges { name?: string; rate?: number | null; expires_days?: number | null }
export type ClientFields = ClientChanges & { name: string }
/** `token` is the key itself, only in the answer that creates it. */
export interface NewClient extends Client { token: string }

export interface Connection { id: string; label: string; url: string; default_url: string; needs_key: boolean; has_key: boolean; accounts: ConnectionAccount[] }
/** One saved key. `resting`: for how many models it is at its limit now. */
export interface ConnectionAccount { id: string; name: string; resting: number }
export interface ConnectionFields { url: string }
export interface AccountFields { key: string; name?: string }
/** `failed`: `latest` was tried and undone. `note` says why, or why it waits. */
export interface ProviderUpdate { id: string; current: string; latest: string; newer: boolean; state: 'idle' | 'waiting' | 'updating'; failed: boolean; note: string; auto: boolean }
/** `ready` is false until the updater is set up on the server; `checked` is in seconds. */
export interface ProviderUpdates { ready: boolean; checked: number | null; providers: ProviderUpdate[] }
export interface ConnectionTest { ok: boolean; message: string }

export type DashboardKind = 'frame' | 'proxy'
export interface OverviewProvider {
  id: string; label: string; dashboard: DashboardKind; port: number; connected: boolean
  healthy: boolean | null; available: number | null; disabled: number | null; cooled: number | null
  /** Unix seconds of the first failed check, once a connected provider has been down for 15 minutes. */
  down_since: number | null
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
export interface BenchmarkOptions { include_assumed?: boolean; include_disabled?: boolean; parallel?: number; routers?: string[] }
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

/** One finished run, without its results. */
export interface BenchmarkSummary {
  id: string; state: string; started_at: number; finished_at: number
  /** Seconds between a cancel and its continue; runs saved before this have none. */
  paused_s?: number
  planned_routes: number; attempted: number; tested: number; passed: number; failed: number
  can_continue: boolean
}

export interface ProbeResult {
  router: string; model_id: string; upstream_id?: string | null; passed: boolean; error?: string | null
  first_ms: number | null; total_ms: number | null; at: number
}
export interface AutoProbeStatus { enabled: boolean; daily_requests: number; used_today: number; results: ProbeResult[] }

export type TurnLabel = 'good' | 'bad' | 'wrong_model'
export interface SessionRow {
  id: string; client: string; session_id: string; started_at: number; last_at: number
  turns: number; errors: number; models: string[]; labels: Record<TurnLabel, number>
}
export interface SessionList { sessions: SessionRow[]; next: string | null }
export interface SessionFilter { cursor?: string; label?: string; provider?: string }
export interface SessionAttempt { router: string; model_id: string; upstream_id: string; outcome: string; ms: number }
export interface SessionTurn {
  id: string; at: number; public_model: string; status: number; error: string | null
  attempts: SessionAttempt[]; reported_model: string | null; first_ms: number | null; total_ms: number
  usage: Record<string, unknown> | null; label: TurnLabel | null; note: string | null
  /** Recorded as sent, so any JSON value. */
  new_messages: unknown[]; system: unknown; tools: string[]; response: unknown
}
export interface SessionDetail extends SessionRow { items: SessionTurn[] }
export interface SessionSettings { limit_gb: number; used_bytes: number; dropped: number }

export type AnalysisRange = '24h' | '7d' | '30d' | 'all'
export type TokenKind = 'input' | 'cached' | 'output'
export type FailReason = 'timeout' | 'rate_limited' | 'rejected' | 'error'
export interface ResultCounts { answered: number; failed: number; stopped: number }
export interface AnalysisModel { provider: string; model: string }
export interface AnalysisSpeed { count: number; typical: number | null; slow: number | null }
/** `spread` counts the answers below each of `steps` seconds, then the slower ones. */
export interface SpeedSeries { typical: (number | null)[]; slow: (number | null)[]; all: AnalysisSpeed; steps: number[]; spread: number[] }
export interface AnalysisTotals {
  requests: number; failed: number; success_rate: number | null; first_ms: number | null; first_slow_ms: number | null
  tokens: number | null; answer_tokens: number | null
}
/** Every list of a series holds one value for each of `buckets`, the first at `start` (Unix seconds). */
export interface AnalysisData {
  start: number; bucket_s: number; buckets: number
  /** False while turns from before this page are still being counted. */
  complete: boolean
  totals: AnalysisTotals
  /** All rows of each list. The lists themselves hold the first 10, or everything when asked in full. */
  counts: Record<'models' | 'clients' | 'fastest' | 'slowest' | 'failing' | 'tokens', number>
  /** The same length of time just before. Null when it was not recorded in full. */
  previous: AnalysisTotals | null
  traffic: Record<keyof ResultCounts, number[]> & {
    /** Monday first, 24 hours each. */
    hours: number[][]
    models: ({ name: string } & ResultCounts)[]; clients: ({ name: string } & ResultCounts)[]
    providers: { name: string; answered: number }[]
  }
  speed: {
    first: SpeedSeries; total: SpeedSeries; providers: ({ name: string } & AnalysisSpeed)[]
    fastest: (AnalysisModel & AnalysisSpeed)[]; slowest: (AnalysisModel & AnalysisSpeed)[]
  }
  reliability: {
    reasons: Record<FailReason, number[]>; failover: { first: number; other: number; none: number }
    providers: { name: string; answered: number[]; tried: number[] }[]
    models: (AnalysisModel & { failed: number; tried: number })[]
  }
  /** Regular checks of the connected providers. `cooled` is the average number of routes in cooldown. */
  health: { since: number | null; providers: { name: string; checked: number[]; healthy: number[]; cooled: (number | null)[] }[] }
  tokens: Record<TokenKind, number[]> & {
    reported: number; unreported: number; models: (AnalysisModel & Record<TokenKind, number>)[]
  }
}

export type MediaKindId = 'embedding' | 'rerank' | 'speech' | 'transcription' | 'image' | 'video' | 'decision' | 'ocr' | 'search'
/** `free` false: its provider names no price. */
export interface MediaModel { router: string; model_id: string; free: boolean }
type MediaPlace = Omit<MediaModel, 'free'>
/** One kind of work that is not chat. */
export interface MediaKind {
  id: MediaKindId; label: string; model: string; path: string
  state: 'ready' | 'resting' | 'choose' | 'missing' | 'none'
  /** Another model never steps in. */
  one_model: boolean
  options: number; free: number
  /** Null: chosen automatically. */
  chosen: MediaPlace | null
  current: MediaPlace | null
  resting_until: number | null
  last: (MediaPlace & { at: number; ok: boolean; ms: number; message: string | null }) | null
}
export interface MediaAnswer { blob: Blob; provider: string | null }

export interface ChatMessage { role: 'user' | 'assistant'; content: string }

/** `route` is asked now or gave the answer; the `failed` ones were tried before it. */
export interface ChatProgress {
  route: MediaPlace | null
  failed: (MediaPlace & { outcome: string; ms: number })[]
}

/** Newest first in the list. Times are in seconds. */
export type AppNotification = { at: number; unread: boolean } & (
  | { kind: 'provider_down' | 'provider_up'; provider: string; since: number }
  | { kind: 'tier_low' | 'tier_ok'; tier: string; left: number }
  | { kind: 'backup_failed' }
  | { kind: 'provider_updated' | 'update_failed'; provider: string; from: string; to: string }
  | { kind: 'benchmark_completed' | 'benchmark_failed'; run: string; passed: number; tested: number })

export interface Backup { name: string; kind: 'daily' | 'manual' | 'restore'; at: number; size: number }

export interface Transport {
  /** Streams the answer to `onText`; `onProgress` also runs while no route has answered yet. */
  chat(model: string, messages: ChatMessage[], onText: (text: string) => void, onProgress: (progress: ChatProgress) => void, signal?: AbortSignal): Promise<void>

  getMedia(signal?: AbortSignal): Promise<{ kinds: MediaKind[] }>
  getMediaModels(kind: MediaKindId, signal?: AbortSignal): Promise<{ models: MediaModel[] }>
  putMediaModel(kind: MediaKindId, model: MediaPlace | null): Promise<MediaKind>
  testMedia(kind: MediaKindId, body: Record<string, unknown> | FormData, signal?: AbortSignal): Promise<MediaAnswer>

  getAnalysis(range: AnalysisRange, signal?: AbortSignal, full?: boolean): Promise<AnalysisData>

  getAutoProbe(signal?: AbortSignal): Promise<AutoProbeStatus>
  putAutoProbe(enabled: boolean, dailyRequests: number): Promise<AutoProbeStatus>

  listSessions(filter: SessionFilter, signal?: AbortSignal): Promise<SessionList>
  getSession(id: string, signal?: AbortSignal): Promise<SessionDetail>
  labelTurn(turnId: string, label: TurnLabel | null, note: string): Promise<void>
  deleteSession(id: string): Promise<void>
  /** The address of the JSONL download. */
  sessionsExportUrl(labelledOnly: boolean): string
  getSessionSettings(signal?: AbortSignal): Promise<SessionSettings>
  putSessionSettings(limitGb: number): Promise<SessionSettings>

  getAuth(signal?: AbortSignal): Promise<AuthState>
  setup(code: string, password: string): Promise<void>
  login(password: string): Promise<void>
  logout(): Promise<void>

  listClients(signal?: AbortSignal): Promise<Client[]>
  createClient(fields: ClientFields): Promise<NewClient>
  /** Changes only the fields that are given. */
  updateClient(id: string, changes: ClientChanges): Promise<Client>
  /** The old key stops at once. */
  rotateClient(id: string): Promise<NewClient>
  deleteClient(id: string): Promise<void>

  listConnections(signal?: AbortSignal): Promise<Connection[]>
  saveConnection(id: string, fields: ConnectionFields): Promise<void>
  addAccount(id: string, fields: AccountFields): Promise<void>
  removeAccount(id: string, accountId: string): Promise<void>
  testConnection(id: string, signal?: AbortSignal): Promise<ConnectionTest>

  getUpdates(signal?: AbortSignal): Promise<ProviderUpdates>
  /** The server looks for new versions; `checked` changes when it is done. */
  checkUpdates(): Promise<ProviderUpdates>
  installUpdate(id: string): Promise<ProviderUpdates>
  setAutoUpdate(id: string, auto: boolean): Promise<ProviderUpdates>

  /** `boot` changes each time the server starts. */
  listBackups(signal?: AbortSignal): Promise<{ boot: string; backups: Backup[] }>
  makeBackup(): Promise<void>
  deleteBackups(names: string[]): Promise<void>
  /** A ZIP file that opens every saved key. */
  downloadBackup(name: string, password: string): Promise<Blob>
  /** The server restarts after its answer. */
  restoreBackup(name: string): Promise<void>
  restoreBackupFile(file: Blob): Promise<void>

  getOverview(signal?: AbortSignal): Promise<Overview>

  getNotifications(signal?: AbortSignal): Promise<{ notifications: AppNotification[] }>
  /** Marks everything up to `at` as read; `clear` also removes it from the list. */
  putNotifications(at: number, clear: boolean): Promise<void>

  /** `cached`: the last list the server fetched, at once; it may be old. */
  getFreeModels(includeDisabled?: boolean, signal?: AbortSignal, cached?: boolean): Promise<FreeModels>
  getFreeModelsChoices(signal?: AbortSignal): Promise<FreeModelsChoices>
  getFreeModelsAdmin(signal?: AbortSignal): Promise<{ admin_login: boolean }>
  putFreeModelsAdmin(email: string, password: string): Promise<{ admin_login: boolean }>
  enableFreeModelsRoute(router: string, modelId: string): Promise<{ result: 'enabled' | 'already enabled' }>
  putFreeModelsPinned(id: string, pinned: boolean): Promise<FreeModelsChoices>
  /** `to` is the ID of a named model; null undoes the move. */
  moveFreeModels(what: Movable, to: string | null): Promise<FreeModelsChoices>
  /** `tier` null lets the providers and tests decide again. */
  putFreeModelsTier(id: string, tier: string | null): Promise<FreeModelsChoices>
  putFreeModelsEvidence(evidence: RouteEvidence): Promise<RouteCandidate>
  /** Keeps one route out of Smart and tests, or allows it again. */
  stopFreeModelsRoute(route: BenchmarkRoute, stopped: boolean): Promise<void>
  renewFreeModelsEvidence(): Promise<{ renewed: number }>
  /** `maxRequests` null tests every route (full sweep). */
  previewFreeModelsBenchmark(routes: BenchmarkRoute[], maxRequests: number | null, timeoutSeconds: number, options?: BenchmarkOptions, signal?: AbortSignal): Promise<BenchmarkPreview>
  startFreeModelsBenchmark(previewId: string): Promise<{ id: string }>
  listFreeModelsBenchmarks(signal?: AbortSignal): Promise<BenchmarkSummary[]>
  getActiveFreeModelsBenchmark(signal?: AbortSignal, since?: number): Promise<BenchmarkSnapshot | null>
  getFreeModelsBenchmark(id: string, signal?: AbortSignal, since?: number): Promise<BenchmarkSnapshot>
  cancelFreeModelsBenchmark(id: string): Promise<BenchmarkSnapshot>
  continueFreeModelsBenchmark(id: string): Promise<BenchmarkSnapshot>
}
