// Demo data for ?fake=1. Nothing here is real.
import type { AppNotification, BenchmarkCoverage, Client, Connection, FreeModel, Overview, RouteCandidate } from './types'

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
  connection('freellmapi', 'FreeLLMAPI', 'http://freellmapi:3001'),
  connection('omniroute', 'OmniRoute', 'http://omniroute:20128'),
  connection('freeclaudecode', 'FreeClaudeCode', 'http://fcc:80'),
  connection('openllm', 'OpenLLM', 'https://www.openllm.sh', ['Personal', 'Work', 'Spare']),
]
connections[3].free_models = ['openllm/deepseek-v4.1-flash', 'openllm/qwen/qwen3.7-plus']

export const strategy = [
  'Only qualified routes assigned to this tier are used; no paid fallback or different model.',
  'Verified-free routes rank ahead of assumed-free routes; assumed routes require the Smart opt-in.',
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
    router: 'openllm', model_id: 'demo/beta-mini', upstream_id: 'demo', tier: 'light', available: true,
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
    id: 'freemodels-demo-beta', label: 'Demo Beta', tier: null, available: false, pinned: false, group: 2,
    strategy: ['Fastest reliable route first.'], smart_routes: [],
    routes: [{ router: 'openllm', model_id: 'demo/beta-mini', upstream_id: 'demo', tier: null, pricing: 'unknown', status: 'Needs a tier' }],
  },
]

const provider = (
  id: string, label: string, dashboard: 'frame' | 'proxy' | 'link', port: number | null,
  healthy: boolean | null, available: number | null, disabled: number | null, cooled: number | null, connected = true,
  down_since: number | null = null,
) => ({ id, label, dashboard, port, connected, healthy, available, disabled, cooled, down_since })

export const overview: Overview = {
  providers: [
    provider('freellmapi', 'FreeLLMAPI', 'frame', 29652, true, 12, 3, 0),
    provider('omniroute', 'OmniRoute', 'frame', 29651, false, null, null, null, true, now - 7800),
    provider('freeclaudecode', 'FreeClaudeCode', 'proxy', 29657, true, 4, 0, 0),
    provider('openllm', 'OpenLLM', 'link', null, true, 5, 0, 1),
  ],
  tiers: tiers.map((tier) => ({ id: tier.id, label: tier.label, available: tier.available, routes: tier.routes!.length })),
  routes: { free: 23, qualified: 2, expired_assignments: 1 },
  recent: { success_rate: 0.87, first_token_ms: null },
  recent_routes: [
    { provider: 'freellmapi', model: 'demo/alpha-70b', last_used_at: now - 60, success_rate: 0.95, first_token_ms: 410 },
    { provider: 'openllm', model: 'demo/beta-mini', last_used_at: now - 300, success_rate: 0.4, first_token_ms: null },
    ...Array.from({ length: 60 }, (_, n) => ({ provider: 'omniroute', model: `demo/vendor-name/used-long-model-name-${n + 1}:free`, last_used_at: now - 600 * (n + 1), success_rate: 1, first_token_ms: 900 + 70 * n })),
  ],
  cooldowns: [
    { provider: 'openllm', model: 'demo/beta-mini', until: now + 900 },
    ...Array.from({ length: 8 }, (_, n) => ({ provider: 'omniroute', model: `demo/cooled-${n + 1}`, until: now + 1800 + 60 * n })),
  ],
}

export const notifications: AppNotification[] = [
  { kind: 'tier_low', tier: 'extreme', left: 1, at: now - 1200, unread: true },
  { kind: 'provider_down', provider: 'omniroute', since: now - 7800, at: now - 6900, unread: true },
  { kind: 'benchmark_completed', run: 'bench_demo0', passed: 2, tested: 3, at: now - 86305, unread: true },
  { kind: 'provider_up', provider: 'openllm', since: now - 175000, at: now - 172000, unread: false },
]
