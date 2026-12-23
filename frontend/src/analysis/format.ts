import { ROUTER_LABELS } from '../lib/freemodels-ui'
import type { AnalysisData, AnalysisModel } from '../api/api'

export interface Series { name: string; color: string; values: (number | null)[] }
export interface ChartTable { head: string[]; rows: (string | number)[][] }
export interface Slice { name: string; color: string; value: number }
/** One number of a stats panel: its chart and the two tiles beside it. */
export interface StatTab {
  label: string; kind: 'columns' | 'lines'; series: Series[]; format: (value: number) => string; top?: number; empty: boolean
  tiles: { label: string; value: string; change?: string }[]
}
export interface Bar { name: string; icon: string; note?: string; value: number; text: string }

const compactFormat = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 })
const plainFormat = new Intl.NumberFormat('en')
export const number = (value: number | null) => value === null ? 'No data' : (value < 10_000 ? plainFormat : compactFormat).format(value)
export const share = (value: number | null) => value === null ? 'No data' : `${Math.round(value * 100)}%`
/** A share that never rounds a small part down to nothing. */
export const part = (value: number, whole: number) => value && value / whole < .01 ? '< 1%' : share(value / whole)
const arrow = (text: string, difference: number) => `${text} ${difference < 0 ? '↓' : '↑'}`
/** How much a number grew or fell since the time before, when both are known. */
export function change(now: number | null, before: number | null | undefined): string | undefined {
  if (now === null || !before) return undefined
  const percent = Math.round((now / before - 1) * 100)
  return percent ? arrow(percent > 999 ? '> 999%' : `${Math.abs(percent)}%`, percent) : 'Same'
}
/** The same for a share, in percentage points. */
export function points(now: number | null, before: number | null | undefined): string | undefined {
  if (now === null || before === null || before === undefined) return undefined
  const difference = Math.round((now - before) * 100)
  return difference ? arrow(`${Math.abs(difference)} pts`, difference) : 'Same'
}
export const duration = (ms: number | null) =>
  ms === null ? 'No data' : ms < 1000 ? `${Math.round(ms)} ms` : ms < 60_000 ? `${+(ms / 1000).toFixed(1)} s` : `${+(ms / 60_000).toFixed(1)} min`

export const sum = (values: (number | null)[]) => values.reduce<number>((total, value) => total + (value ?? 0), 0)

const day = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' })
const hour = new Intl.DateTimeFormat(undefined, { hour: 'numeric' })
export const dayOf = (seconds: number) => day.format(seconds * 1000)

/** The names that fit under a chart: each once, at least `every` places apart. */
export function thinned(ticks: string[], every: number): { at: number; text: string }[] {
  const kept: { at: number; text: string }[] = []
  ticks.forEach((text, at) => {
    const last = kept[kept.length - 1]
    if (text !== ticks[at - 1] && (!last || at - last.at >= every)) kept.push({ at, text })
  })
  return kept
}

/** What the axis and the tooltip call each bucket. */
export function bucketLabels({ start, bucket_s, buckets }: AnalysisData): { ticks: string[]; labels: string[] } {
  const at = Array.from({ length: buckets }, (_, index) => (start + index * bucket_s) * 1000)
  if (bucket_s < 86400) {
    return {
      ticks: at.map((time) => (buckets <= 25 ? hour : day).format(time)),
      labels: at.map((time) => `${day.format(time)}, ${hour.format(time)} – ${hour.format(time + bucket_s * 1000)}`),
    }
  }
  const labels = at.map((time) => bucket_s === 86400 ? day.format(time) : `${day.format(time)} – ${day.format(time + (bucket_s - 86400) * 1000)}`)
  return { ticks: at.map((time) => day.format(time)), labels }
}

/** Clean axis values from 0 to at least `top`, about four steps. */
export function axis(top: number): number[] {
  const rough = Math.max(top, 1e-9) / 4
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = ([1, 2, 5].find((size) => size * power >= rough) ?? 10) * power
  return Array.from({ length: Math.ceil(top / step - 1e-9) + 1 }, (_, index) => +(index * step).toPrecision(12))
}

export function tableOf(first: string, labels: string[], series: Series[], format: (value: number) => string): ChartTable {
  return {
    head: [first, ...series.map((item) => item.name)],
    rows: labels.map((label, index) => [label, ...series.map((item) => {
      const value = item.values[index]
      return value === null ? 'No data' : format(value)
    })]),
  }
}

export const providerIcon = (id: string | null) => id !== null && id in ROUTER_LABELS ? `p-${id}` : 'models'

export const modelBar = ({ provider, model }: AnalysisModel) => ({
  name: model ?? 'All others', where: provider === null ? '' : ROUTER_LABELS[provider] ?? provider,
  icon: providerIcon(provider),
})
