import type { AnalysisData, AnalysisTotals } from '../api/api'
import { change, dayOf, duration, number, part, points, share, sum } from './format'

/** A number with one line that explains it, and a bar when it is a share of something. */
export interface Tile { label: string; value: string; change?: string; detail: string; bar?: { share: number; color: string; rest: string } }

const DAY = 86400
const NOTHING = 'Nothing recorded'
const REST = 'var(--free)'
const hour = new Intl.DateTimeFormat(undefined, { hour: 'numeric' })

/** "13 per day", or per hour when the time shown is about a day. */
function pace(total: number, { start }: AnalysisData): string {
  const seconds = Math.max(Date.now() / 1000 - start, 3600)
  const [size, name] = seconds <= 1.5 * DAY ? [3600, 'hour'] : [DAY, 'day']
  const value = total / (seconds / size)
  return `${number(value < 10 ? Math.round(value * 10) / 10 : Math.round(value))} per ${name}`
}

/** When most of `values` were recorded. */
function busiest(values: number[], { start, bucket_s, buckets }: AnalysisData): string {
  const hours = buckets * bucket_s <= 1.5 * DAY
  const groups = new Map<string, number>()
  values.forEach((value, index) => {
    const at = start + index * bucket_s
    const name = hours ? hour.format(at * 1000) : dayOf(at)
    groups.set(name, (groups.get(name) ?? 0) + value)
  })
  const [name] = [...groups].reduce((best, item) => item[1] > best[1] ? item : best)
  return `${bucket_s > DAY ? `busiest ${bucket_s / DAY} days from` : `busiest ${hours ? 'hour' : 'day'}`} ${name}`
}

const portion = (value: number, whole: number, what: string, color: string) => ({
  detail: whole ? `${part(value, whole)} of ${number(whole)} ${what}` : NOTHING,
  bar: whole ? { share: value / whole, color, rest: REST } : undefined,
})

export function requestsTile(data: AnalysisData): Tile {
  const { totals, previous, traffic: { answered, failed, stopped } } = data
  const all = answered.map((value, index) => value + failed[index] + stopped[index])
  return {
    label: 'Total requests', value: number(totals.requests), change: change(totals.requests, previous?.requests),
    detail: totals.requests ? `${pace(totals.requests, data)} · ${busiest(all, data)}` : NOTHING,
  }
}

export function successTile({ totals, previous, traffic }: AnalysisData): Tile {
  const rate = totals.success_rate
  return {
    label: 'Success rate', value: share(rate), change: points(rate, previous?.success_rate),
    detail: rate === null ? NOTHING : `${number(sum(traffic.answered))} answered · ${number(totals.failed)} failed`,
    bar: rate === null ? undefined : { share: rate, color: 'var(--chart-1)', rest: 'var(--chart-bad)' },
  }
}

export const failedTile = ({ totals, previous }: AnalysisData): Tile => ({
  label: 'Failed requests', value: number(totals.failed), change: change(totals.failed, previous?.failed),
  ...portion(totals.failed, totals.requests, 'requests', 'var(--chart-bad)'),
})

export function stoppedTile({ totals, traffic }: AnalysisData): Tile {
  const stopped = sum(traffic.stopped)
  return { label: 'Stopped by client', value: number(stopped), ...portion(stopped, totals.requests, 'requests', 'var(--chart-off)') }
}

export const tokensTile = (data: AnalysisData): Tile => ({
  label: 'Total tokens', value: number(data.totals.tokens), change: change(data.totals.tokens, data.previous?.tokens),
  detail: data.totals.tokens === null ? NOTHING : `${pace(data.totals.tokens, data)} · ${number(data.tokens.reported)} answers`,
})

export function answerTokensTile({ totals, previous, tokens }: AnalysisData): Tile {
  const average = (values: number[]) => number(Math.round(sum(values) / tokens.reported))
  return {
    label: 'Per answer', value: number(totals.answer_tokens && Math.round(totals.answer_tokens)), change: change(totals.answer_tokens, previous?.answer_tokens),
    detail: tokens.reported ? `${average([...tokens.input, ...tokens.cached])} in · ${average(tokens.output)} out` : NOTHING,
  }
}

type Speed = { typical: number | null; slow: number | null }
export function speedTiles({ typical, slow }: Speed, before: Speed | undefined, what = ''): Tile[] {
  return [
    { label: `Typical${what}`, value: duration(typical), change: change(typical, before?.typical), detail: typical === null ? NOTHING : 'Half of the answers are faster' },
    { label: `Slow${what}`, value: duration(slow), change: change(slow, before?.slow), detail: slow === null ? NOTHING : '95 of 100 answers are faster' },
  ]
}

export const firstToken = (totals: AnalysisTotals | null): Speed | undefined => totals ? { typical: totals.first_ms, slow: totals.first_slow_ms } : undefined

export const triesTiles = (failed: number, all: number, mostly: string): Tile[] => [
  { label: 'Failed tries', value: number(failed), detail: failed ? `Mostly: ${mostly}` : NOTHING },
  { label: 'Share of tries', value: all ? share(failed / all) : 'No data', ...portion(failed, all, 'tries', 'var(--chart-bad)'), detail: all ? `${number(failed)} of ${number(all)} tries failed` : NOTHING },
]

export function benchmarkTiles(passed: number, failed: number, runs: number, latest: number | undefined): Tile[] {
  const tested = passed + failed
  return [
    { label: 'Runs', value: number(runs), detail: latest === undefined ? NOTHING : `Latest ${dayOf(latest)}` },
    { label: 'Routes that passed', value: tested ? share(passed / tested) : 'No data', detail: tested ? `${number(passed)} passed · ${number(failed)} failed` : NOTHING,
      bar: tested ? { share: passed / tested, color: 'var(--chart-1)', rest: 'var(--chart-bad)' } : undefined },
  ]
}
