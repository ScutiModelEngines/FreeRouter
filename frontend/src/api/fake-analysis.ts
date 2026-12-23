// Demo numbers of the Analysis page in ?fake=1.
import type { AnalysisData, AnalysisRange } from './types'

const SHAPE: Record<AnalysisRange, [buckets: number, seconds: number]> = { '24h': [25, 3600], '7d': [29, 21600], '30d': [31, 86400], all: [18, 604800] }
const PROVIDERS = ['freellmapi', 'omniroute', 'openllm', 'freeclaudecode']
const MODELS = ['alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta', 'eta', 'theta', 'iota', 'kappa', 'lambda', 'mu']

/** The same number for the same place, from 0 to 1. */
const noise = (seed: number) => { const value = Math.sin(seed * 12.9898) * 43758.5453; return value - Math.floor(value) }

export function fakeAnalysis(range: AnalysisRange, full = false): AnalysisData {
  const rows = (count: number) => Array.from({ length: full ? count : Math.min(count, 10) }, (_, index) => index)
  const [buckets, size] = SHAPE[range]
  const busy = size / 3600
  const start = Math.floor(Date.now() / 1000 / size) * size - (buckets - 1) * size
  const list = (value: (index: number) => number) => Array.from({ length: buckets }, (_, index) => Math.round(value(index)))
  const wave = (index: number) => 1 + Math.sin(index / 2.4) * .6 + noise(index) * .5
  const answered = list((index) => 9 * busy * wave(index))
  const total = (values: number[]) => values.reduce((sum, value) => sum + value, 0)
  const route = (index: number) => ({ provider: PROVIDERS[index % 3], model: `demo/${MODELS[index % 12]}${index < 12 ? '' : `-${Math.floor(index / 12) + 1}`}` })
  const speed = (index: number) => ({ count: Math.max(3, 80 - index * 5), typical: 320 + index * 190, slow: 900 + index * 640 })
  const failed = list((index) => busy * noise(index + 40) * 1.6)
  const stopped = list((index) => busy * noise(index + 80))
  const input = list((index) => answered[index] * 2100)
  const cached = list((index) => answered[index] * 3400 * noise(index + 7))
  const output = list((index) => answered[index] * 420)
  const requests = total(answered)
  const tokens = total(input) + total(cached) + total(output)
  const totals = {
    requests: requests + total(failed) + total(stopped), failed: total(failed), success_rate: requests / (requests + total(failed)), first_ms: 640, first_slow_ms: 2900,
    tokens, answer_tokens: tokens / Math.round(requests * .9),
  }
  const spread = (...parts: number[]) => parts.map((part) => Math.round(part * requests))
  return {
    start, bucket_s: size, buckets, complete: true,
    totals, counts: { models: 5, clients: 3, fastest: 64, slowest: 64, failing: 23, tokens: 118 },
    previous: range === 'all' ? null : {
      requests: Math.round(totals.requests * .89), failed: Math.round(totals.failed * 1.2), success_rate: totals.success_rate - .03, first_ms: 720, first_slow_ms: 2700,
      tokens: Math.round(tokens * .84), answer_tokens: totals.answer_tokens * .95,
    },
    traffic: {
      answered, failed, stopped,
      hours: Array.from({ length: 7 }, (_, day) => Array.from({ length: 24 }, (_, hour) =>
        Math.round(Math.max(0, Math.sin((hour - 7) / 5)) * (day > 4 ? 9 : 24) + noise(day * 24 + hour) * 4))),
      models: ['freemodels-standard', 'freemodels-light', 'freemodels-heavy', 'freemodels-extreme', 'demo-named'].map((name, index) => {
        const share = Math.round(requests / (index + 2))
        return { name, answered: share, failed: Math.round(share * .06), stopped: Math.round(share * .02) }
      }),
      clients: [['demo0001', 0.7], ['demo0002', .2], ['demo-gone', .1]].map(([name, share]) =>
        ({ name: String(name), answered: Math.round(requests * Number(share)), failed: Math.round(9 * Number(share)), stopped: 0 })),
      providers: PROVIDERS.map((name, index) => ({ name, answered: Math.round(requests / (index * 1.4 + 2.2) / 1.326) })),
    },
    speed: {
      first: { typical: list((index) => 520 + noise(index) * 320), slow: list((index) => 1700 + noise(index + 9) * 1900), all: { count: requests, typical: 640, slow: 2900 }, steps: [1, 3, 10], spread: spread(.62, .27, .08, .03) },
      total: { typical: list((index) => 3100 + noise(index + 3) * 1500), slow: list((index) => 9000 + noise(index + 5) * 8000), all: { count: requests, typical: 3900, slow: 14200 }, steps: [5, 15, 60], spread: spread(.58, .33, .07, .02) },
      providers: PROVIDERS.map((name, index) => ({ name, ...speed(index) })),
      fastest: rows(64).map((index) => ({ ...route(index), ...speed(index) })),
      slowest: rows(64).map((index) => 63 - index).map((index) => ({ ...route(index), ...speed(index) })),
    },
    reliability: {
      reasons: {
        timeout: list((index) => busy * noise(index + 11) * 1.2), rate_limited: list((index) => busy * noise(index + 21) * 2.4),
        rejected: list((index) => busy * noise(index + 31) * .6), error: list((index) => busy * noise(index + 41) * .8),
      },
      failover: { first: Math.round(requests * .82), other: Math.round(requests * .18), none: total(failed) },
      providers: PROVIDERS.map((name, row) => {
        const tried = list((index) => (noise(index + row * 50) > .12 ? 4 + noise(index + row) * 20 : 0))
        return { name, tried, answered: tried.map((value, index) => Math.round(value * (1 - noise(index * 3 + row) * row * .13))) }
      }),
      models: rows(23).map((index) => ({ ...route(index), failed: 46 - index * 2, tried: 60 + index * 9 })),
    },
    health: {
      since: start + 3 * size,
      providers: PROVIDERS.map((name, row) => {
        const checked = list((index) => index < 3 ? 0 : size / 300)
        const down = (index: number) => row === 1 && index % 9 === 5 ? .4 : noise(index * 5 + row) > .93 ? .08 : 0
        return {
          name, checked, healthy: checked.map((count, index) => Math.round(count * (1 - down(index)))),
          cooled: checked.map((count, index) => count ? noise(index * 7 + row * 31) * (6 - row) : null),
        }
      }),
    },
    tokens: {
      input, cached, output, reported: Math.round(requests * .9), unreported: Math.round(requests * .1),
      models: rows(118).map((index) => ({ ...route(index), input: Math.round(total(input) / (index + 3)), cached: Math.round(total(cached) / (index + 3)), output: Math.round(total(output) / (index + 3)) })),
    },
  }
}
