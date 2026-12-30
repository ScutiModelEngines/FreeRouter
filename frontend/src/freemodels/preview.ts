import type { BenchmarkCoverage, BenchmarkPreview } from '../api/types'

export interface PlanRoute { router: string; model: string; pricing: string; use: string; href: string; checked: string }
export interface PlanView {
  headline: string
  notes: string[]
  warning: string
  coverage: BenchmarkCoverage[]
  routes: PlanRoute[]
  reasons: [string, number][]
  excluded: { router: string; model_id: string; reason: string }[]
}

const PRICES: Record<string, string> = { paid: 'Paid, you are charged', assumed: 'Unknown, may cost money' }

export function buildPreview(answer: BenchmarkPreview, scope: string, running: boolean): PlanView {
  const eligible = answer.eligible ?? []
  const excluded = answer.excluded ?? []
  const reasons = new Map<string, number>()
  for (const item of excluded) reasons.set(item.reason, (reasons.get(item.reason) ?? 0) + 1)
  const unknown = eligible.filter((item) => item.pricing === 'assumed').length
  const paid = eligible.filter((item) => item.pricing === 'paid').length
  const costly = [paid && `${paid} paid`, unknown && `${unknown} with an unknown price`].filter(Boolean).join(' and ')
  return {
    headline: `${eligible.length} routes scheduled · up to ${answer.max_generation_requests ?? eligible.length * 2} generation requests`
      + (answer.deferred ? ` · ${answer.deferred} deferred by the request cap` : ''),
    notes: [
      scope,
      `Up to ${answer.parallel ?? 16} routes run in parallel. Rate-limited or timed-out routes move to the end and retry once.`,
      'The preview sent no generation requests and did not check remaining quota.',
      running ? 'A run is already active.' : '',
    ].filter(Boolean),
    warning: costly ? `This run includes routes that can cost money: ${costly}. Smart may use the ones that pass.` : '',
    coverage: answer.coverage ?? [],
    routes: eligible.map((item) => {
      // Only a web address may become a link.
      const href = /^https?:\/\//i.test(item.pricing_source ?? '') ? item.pricing_source! : ''
      return {
        router: item.router,
        model: item.model_id,
        pricing: PRICES[item.pricing ?? ''] ?? 'Free verified',
        use: item.benchmark_only ? 'Benchmark only' : 'Can qualify for Smart',
        href,
        checked: href ? new Date((item.pricing_checked_at ?? 0) * 1000).toLocaleDateString() : '',
      }
    }),
    reasons: [...reasons],
    excluded,
  }
}
