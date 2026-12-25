import type { FreeModel, Movable, RouteCandidate } from './types'

/** Moves routes between the demo models as the server does. Changes `named` in place. */
export function fakeMoves(named: FreeModel[]) {
  const home = new Map(named.flatMap((model) => model.routes!.map((route) => [route, model] as const)))
  const all = [...named]
  const merged = new Map<string, string>()
  const single = new Map<RouteCandidate, string>()

  function move(what: Movable, to: string | null) {
    if ('id' in what) {
      if (to) merged.set(what.id, to)
      else merged.delete(what.id)
    } else {
      const route = [...home.keys()].find((item) => item.router === what.router && item.model_id === what.model_id)!
      if (to) single.set(route, to)
      else single.delete(route)
    }
    for (const model of all) {
      model.routes = [...home].filter(([route, own]) => (single.get(route) ?? merged.get(own.id) ?? own.id) === model.id)
        .map(([route]) => Object.assign(route, { moved: single.has(route) }))
      model.merged = all.filter((item) => merged.get(item.id) === model.id).map(({ id, label }) => ({ id, label }))
    }
    named.splice(0, named.length, ...all.filter((model) => model.routes!.length || model.pinned))
  }
  return { move }
}
