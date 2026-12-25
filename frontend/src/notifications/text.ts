import type { AppNotification } from '../api/api'
import { providerLabel } from '../dashboard/util'

const span = (seconds: number) => {
  const minutes = Math.max(1, Math.round(seconds / 60))
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`
}

/** How a notification reads and looks, and the page a press on it opens. */
export function shown(item: AppNotification) {
  if ('run' in item) {
    const failed = item.kind === 'benchmark_failed'
    return { icon: 'benchmark', tone: failed ? 'bad' : '', title: failed ? 'Benchmark stopped by an error' : 'Benchmark finished', detail: `${item.passed} of ${item.tested} routes passed`, to: `/benchmark/history?run=${encodeURIComponent(item.run)}` }
  }
  if (item.kind === 'provider_down') return { icon: 'info', tone: 'bad', title: `${providerLabel(item.provider)} is down`, detail: `Did not answer for ${span(item.at - item.since)}`, to: `/dashboard/${item.provider}` }
  return { icon: 'check', tone: 'good', title: `${providerLabel(item.provider)} answers again`, detail: `Was down for ${span(item.at - item.since)}`, to: `/dashboard/${item.provider}` }
}
