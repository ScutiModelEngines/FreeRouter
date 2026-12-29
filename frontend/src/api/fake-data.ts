// Demo data for ?fake=1. Nothing here is real.
import type { AppNotification, BenchmarkCoverage, Client, Connection, FreeModel, Overview, ProviderUpdates, RouteCandidate } from './types'

const now = Math.floor(Date.now() / 1000)

export const clients: Client[] = [
  { id: 'demo0001', name: 'Demo laptop', created: now - 9 * 86400, last_used: now - 120 },
  { id: 'demo0002', name: 'Demo script', created: now - 86400, last_used: null, rate: 30, expires: now + 29 * 86400 },
  { id: 'demo0003', name: 'Demo tablet', created: now - 27 * 86400, last_used: now - 5 * 3600, expires: now + 3 * 86400 },
  { id: 'demo0004', name: 'Demo old server', created: now - 40 * 86400, last_used: now - 12 * 86400, rate: 10, expires: now - 10 * 86400 },
]

const connection = (id: string, label: string, url: string, names = ['Account 1']): Connection =>
  ({ id, label, url, default_url: url, needs_key: true, has_key: true, accounts: names.map((name, index) => ({ id: `a${index}`, name, resting: index === 1 ? 3 : 0 })) })

export const connections: Connection[] = [
  connection('freellmapi', 'FreeLLMAPI', 'http://freellmapi:3001', ['Personal', 'Work', 'Spare']),
  connection('omniroute', 'OmniRoute', 'http://omniroute:20128'),
  connection('freeclaudecode', 'FreeClaudeCode', 'http://fcc:80'),
]

export const strategy = [
  'Every route of this tier that passed a test is used, whatever its price. A model without a tier counts as Light.',
  'Free routes go first, then routes with an unknown price. Paid routes go last, after the free routes of every tier tried.',
  'Cooled or unavailable routes are skipped. Active tool turns stay pinned to their route.',
]

export const candidates: RouteCandidate[] = [
  {
    router: 'freellmapi', model_id: 'demo/alpha-70b', upstream_id: 'demo', tier: 'standard', available: true,
    free_verified: true, free_verified_until: now + 5 * 86400, smart_eligible: true, qualified: true, pricing: 'verified',
    assumed: false, cooled: false, cooldown_until: null, recent_success_rate: 0.95, median_latency_ms: 900,
    first_token_ms: 410, last_used_at: now - 60, last_success_at: now - 60,
  },
  {
    router: 'omniroute', model_id: 'demo/beta-mini', upstream_id: 'demo', tier: 'light', available: true,
    smart_eligible: false, qualified: true, pricing: 'assumed', assumed: true, cooled: true, cooldown_until: now + 900,
    recent_success_rate: 0.4, median_latency_ms: null, first_token_ms: null, last_used_at: now - 300, last_success_at: null,
  },
  {
    router: 'freeclaudecode', model_id: 'demo/gamma-large', upstream_id: 'demo', tier: 'heavy', available: true,
    smart_eligible: false, qualified: false, pricing: 'unknown', assignment_expired: true,
    recent_success_rate: null, median_latency_ms: null, first_token_ms: null, last_used_at: null,
  },
  {
    router: 'freellmapi', model_id: 'demo/organization/epsilon-with-a-very-long-name-instruct-preview', upstream_id: 'demo', tier: null,
    available: false, smart_eligible: false, qualified: false, pricing: 'unknown',
  },
]

export const tiers: FreeModel[] = ['Light', 'Standard', 'Heavy', 'Extreme'].map((label) => {
  const tier = label.toLowerCase()
  const routes = candidates.filter((row) => row.tier === tier && row.qualified)
  return { id: `freemodels-${tier}`, label, available: routes.some((row) => row.smart_eligible), routes }
})

export const coverage: BenchmarkCoverage[] = [
  ['Demo Alpha', 'Ready'], ['Demo Beta', 'Test scheduled'],
  ['Demo Gamma', 'Found in catalog; exact model not verified'], ['Demo Delta', 'Found in catalog; exact model not verified'],
  ['Demo Epsilon', 'Not listed in available catalogs'],
].map(([label, status]) => ({ id: `freemodels-${label.toLowerCase().replace(' ', '-')}`, label, status, reasons: [] }))

export const named: FreeModel[] = [
  {
    id: 'freemodels-demo-alpha', label: 'Demo Alpha', tier: 'standard', available: true, pinned: true, group: 1,
    strategy: ['Fastest reliable route first.'], smart_routes: [candidates[0]],
    routes: [{ router: 'freellmapi', model_id: 'demo/alpha-70b', upstream_id: 'demo', tier: 'standard', pricing: 'verified', status: 'Ready' }],
  },
  {
    id: 'freemodels-demo-beta', label: 'Demo Beta', tier: 'light', available: false, pinned: false, group: 2,
    strategy: ['Fastest reliable route first.'], smart_routes: [],
    routes: [{ router: 'omniroute', model_id: 'demo/beta-mini', upstream_id: 'demo', tier: 'light', pricing: 'paid', assumed: true, status: 'Needs a passed test' }],
  },
]

const provider = (
  id: string, label: string, dashboard: 'frame' | 'proxy', port: number,
  healthy: boolean | null, available: number | null, disabled: number | null, cooled: number | null, connected = true,
  down_since: number | null = null,
) => ({ id, label, dashboard, port, connected, healthy, available, disabled, cooled, down_since })

export const overview: Overview = {
  providers: [
    provider('freellmapi', 'FreeLLMAPI', 'frame', 29652, true, 12, 3, 0),
    provider('omniroute', 'OmniRoute', 'frame', 29651, false, null, null, null, true, now - 7800),
    provider('freeclaudecode', 'FreeClaudeCode', 'proxy', 29657, true, 4, 0, 0),
  ],
  tiers: tiers.map((tier) => ({ id: tier.id, label: tier.label, available: tier.available, routes: tier.routes!.length })),
  routes: { free: 23, qualified: 2, expired_assignments: 1 },
  recent: { success_rate: 0.87, first_token_ms: null },
  recent_routes: [
    { provider: 'freellmapi', model: 'demo/alpha-70b', last_used_at: now - 60, success_rate: 0.95, first_token_ms: 410 },
    { provider: 'omniroute', model: 'demo/beta-mini', last_used_at: now - 300, success_rate: 0.4, first_token_ms: null },
    ...Array.from({ length: 60 }, (_, n) => ({ provider: 'omniroute', model: `demo/vendor-name/used-long-model-name-${n + 1}:free`, last_used_at: now - 600 * (n + 1), success_rate: 1, first_token_ms: 900 + 70 * n })),
  ],
  cooldowns: [
    { provider: 'omniroute', model: 'demo/beta-mini', until: now + 900 },
    ...Array.from({ length: 8 }, (_, n) => ({ provider: 'omniroute', model: `demo/cooled-${n + 1}`, until: now + 1800 + 60 * n })),
  ],
}

export const updates: ProviderUpdates = {
  ready: true, checked: now - 7200,
  providers: [
    { id: 'freellmapi', current: '0.16.79', latest: '0.16.86', newer: true, state: 'idle', failed: false, note: '', auto: true },
    { id: 'omniroute', current: '3.8.54', latest: '3.8.56', newer: true, state: 'idle', failed: true, note: 'Did not start, so it was undone.', auto: true },
    { id: 'freeclaudecode', current: '6.20.3', latest: '6.20.3', newer: false, state: 'idle', failed: false, note: '', auto: false },
  ],
}

export const notifications: AppNotification[] = [
  { kind: 'provider_updated', provider: 'freeclaudecode', from: '6.20.0', to: '6.20.3', at: now - 600, unread: true },
  { kind: 'update_failed', provider: 'omniroute', from: '3.8.54', to: '3.8.56', at: now - 700, unread: true },
  { kind: 'tier_low', tier: 'extreme', left: 1, at: now - 1200, unread: true },
  { kind: 'provider_down', provider: 'omniroute', since: now - 7800, at: now - 6900, unread: true },
  { kind: 'benchmark_completed', run: 'bench_demo0', passed: 2, tested: 3, at: now - 86305, unread: true },
  { kind: 'provider_up', provider: 'freeclaudecode', since: now - 175000, at: now - 172000, unread: false },
]
