import type { FreeModel } from '../api/api'
import { activeTierRoutes } from '../lib/freemodels-ui'

const RANK = ['extreme', 'heavy', 'standard', 'light']
export const tierKey = (choice: FreeModel) => choice.id.replace(/^freemodels-/, '')

/** Ready tiers first, then from strong to light. */
export const tierCards = (tiers: FreeModel[]) => [...tiers]
  .sort((a, b) => Number(!a.available) - Number(!b.available) || RANK.indexOf(tierKey(a)) - RANK.indexOf(tierKey(b)))
  .map((choice) => {
    const routes = activeTierRoutes(choice)
    return { choice, routes, first: routes[0], glyph: RANK.includes(tierKey(choice)) ? 't-' + tierKey(choice) : 'plug' }
  })
