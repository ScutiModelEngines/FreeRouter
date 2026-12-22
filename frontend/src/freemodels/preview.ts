import type { BenchmarkPreview } from '../api/api'

export type PreviewItem =
  | { kind: 'text'; text: string; muted?: boolean }
  | { kind: 'route'; text: string; href?: string; linkLabel?: string }
  | { kind: 'excluded'; heading: string; summary: string; rows: string[] }

export function buildPreview(answer: BenchmarkPreview, scope: string, running: boolean): { summary: string; items: PreviewItem[] } {
  const eligible = answer.eligible ?? []
  const excluded = answer.excluded ?? []
  const reasons = new Map<string, number>()
  for (const item of excluded) reasons.set(item.reason, (reasons.get(item.reason) ?? 0) + 1)
  const blocked = excluded.filter((item) => item.reason.startsWith('Blocked by router settings')).length
  const assumed = eligible.filter((item) => item.pricing === 'assumed').length
  const summary = `${scope} ${eligible.length} routes scheduled · up to ${answer.max_generation_requests ?? eligible.length * 2} generation requests.`
    + ` Up to ${answer.parallel ?? 4} routes run in parallel; rate-limited or timed-out routes move to the end and retry once.`
    + (answer.deferred ? ` ${answer.deferred} routes deferred by request budget.` : '')
    + (excluded.length ? ` ${excluded.length} routes excluded${blocked ? `, including ${blocked} blocked by router settings` : ''}.` : '')
    + ' This preview itself sent no generation requests; it lists disabled routes the routers expose, but does not enable them or check remaining quota.'
    + (assumed ? ` ${assumed} assumed-free routes may incur charges.` : '')
    + (running ? ' A run is already active.' : '')
  const items: PreviewItem[] = (answer.coverage ?? []).map(({ label, status, reasons: why }) => ({
    kind: 'text' as const,
    text: `${label}: ${status}${status === 'No eligible route' && why.length ? ` — ${why.join(' ')}` : ''}`,
  }))
  if (eligible.length) items.push({ kind: 'text', text: 'Scheduled routes', muted: true })
  for (const item of eligible) {
    const pricing = item.pricing === 'assumed' ? 'Assumed free — may incur charges' : 'Free verified'
    const purpose = item.benchmark_only ? ' · Benchmark only (does not qualify for Smart)' : ''
    const text = `${item.router} · ${item.model_id} · ${pricing}${purpose}`
    // Only a web address may become a link.
    const source = /^https?:\/\//i.test(item.pricing_source ?? '') ? item.pricing_source! : ''
    items.push(source
      ? { kind: 'route', text, href: source, linkLabel: 'OpenRouter pricing · ' + new Date((item.pricing_checked_at ?? 0) * 1000).toLocaleDateString() }
      : { kind: 'route', text })
  }
  if (excluded.length) {
    items.push({
      kind: 'excluded',
      heading: `Excluded routes (${excluded.length})`,
      summary: [...reasons].map(([reason, count]) => `${count}: ${reason}`).join(' '),
      rows: excluded.map(({ router, model_id, reason }) => `${router} · ${model_id} · ${reason}`),
    })
  }
  return { summary, items }
}
