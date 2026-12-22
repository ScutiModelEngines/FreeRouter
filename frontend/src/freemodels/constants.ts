import { ApiError, UnauthorizedError } from '../api/api'
import type { FreeModels, RouteCandidate } from '../api/api'
import { ROUTER_LABELS } from '../lib/freemodels-ui'

export const ROUTER_OPTIONS: [string, string][] = Object.entries(ROUTER_LABELS)
export const TIER_OPTIONS: [string, string][] = [['light', 'Light'], ['standard', 'Standard'], ['heavy', 'Heavy'], ['extreme', 'Extreme']]
export const TIER_LABELS: Record<string, string> = Object.fromEntries(TIER_OPTIONS)

export interface SelectedRoute { router: string; model_id: string; upstream_id?: string | null }

export function routesKey(row: SelectedRoute): string {
  return JSON.stringify([row.router, row.model_id, row.upstream_id])
}

export function tierLabel(choice: { id?: string; label?: string }): string {
  return choice.label ?? TIER_LABELS[String(choice.id).replace(/^freemodels-/, '')] ?? String(choice.id)
}

export function routerLabel(router: string): string {
  return ROUTER_LABELS[router] ?? router
}

/** Empty for an aborted request and for a lost session, which the app handles itself. */
export function errorText(failure: unknown): string {
  if (failure instanceof UnauthorizedError) return ''
  if (failure instanceof DOMException && failure.name === 'AbortError') return ''
  if (failure instanceof ApiError || failure instanceof Error) return failure.message
  return String(failure)
}

export function sourceText(source: FreeModels['sources'][number]): string {
  return `${source.available} available` + (source.disabled ? `, ${source.disabled} disabled` : '')
    + (source.available || source.disabled ? '' : ' — no routes returned, check the service')
}

export function usableCandidates(data: FreeModels | null): RouteCandidate[] {
  return (data?.candidates ?? []).filter((row) => row && row.router && row.model_id && row.upstream_id)
}
