import type { AppNotification } from '../api/api'
import { providerLabel } from '../dashboard/util'
import { TIER_LABELS } from '../freemodels/constants'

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
  if (item.kind === 'backup_failed') return { icon: 'info', tone: 'bad', title: 'The daily backup failed', detail: 'The server log names the error', to: '/backups' }
  if ('from' in item && item.kind === 'provider_updated') return { icon: 'check', tone: 'good', title: `${providerLabel(item.provider)} is updated`, detail: `From ${item.from} to ${item.to}`, to: '/connections' }
  if ('from' in item) return { icon: 'info', tone: 'bad', title: `The update of ${providerLabel(item.provider)} failed`, detail: `${item.to} was undone, ${item.from} runs`, to: '/connections' }
  if ('tier' in item) {
    const [name, low] = [TIER_LABELS[item.tier] ?? item.tier, item.kind === 'tier_low']
    const title = !low ? `${name} has enough routes again` : item.left ? `${name} is down to one route` : `${name} has no working route`
    return { icon: low ? 'info' : 'check', tone: low ? 'bad' : 'good', title, detail: low ? 'Run a benchmark to find more' : `${item.left} routes work`, to: low ? '/benchmark' : '/models' }
  }
  if (item.kind === 'provider_down') return { icon: 'info', tone: 'bad', title: `${providerLabel(item.provider)} is down`, detail: `Did not answer for ${span(item.at - item.since)}`, to: `/dashboard/${item.provider}` }
  return { icon: 'check', tone: 'good', title: `${providerLabel(item.provider)} answers again`, detail: `Was down for ${span(item.at - item.since)}`, to: `/dashboard/${item.provider}` }
}
