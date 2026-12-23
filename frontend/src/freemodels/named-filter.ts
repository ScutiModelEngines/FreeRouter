import type { FreeModel } from '../api/api'
import { tierLabel } from './constants'

export const NO_TIER = 'none'
export interface NamedFilter { query: string; router: string; tier: string }

export const isFiltering = (filter: NamedFilter) => Boolean(filter.query.trim() || filter.router || filter.tier)

/** Every word must be in the model's name or in the ID of one of its routes. */
export function namedMatches(choice: FreeModel, filter: NamedFilter): boolean {
  const routes = choice.routes ?? []
  if (filter.router && !routes.some((route) => route.router === filter.router)) return false
  if (filter.tier && (choice.tier || NO_TIER) !== filter.tier) return false
  const text = [tierLabel(choice), choice.id, ...routes.map((route) => route.model_id)].join(' ').toLowerCase()
  return filter.query.toLowerCase().split(/\s+/).every((word) => text.includes(word))
}
