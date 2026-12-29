import type { AnalysisData, AnalysisModel, AnalysisSpeed, ResultCounts, Transport } from '../api/api'
import { duration, modelBar, number } from './format'
import type { Bar } from './format'
import type { ListKind } from './list-info'

export interface Names { models: Map<string, string>; clients: Map<string, string> }

export async function loadNames(api: Transport, signal: AbortSignal): Promise<Names> {
  // Without the catalog the lists show the model IDs.
  const [clients, choices, media] = await Promise.all([api.listClients(signal), api.getFreeModelsChoices(signal).catch(() => ({ models: [] })),
    api.getMedia(signal).catch(() => ({ kinds: [] }))])
  return {
    clients: new Map(clients.map((client) => [client.id, client.name])),
    models: new Map([...choices.models.flatMap((model) => model.id && model.label ? [[model.id, model.label] as const] : []),
      ...media.kinds.map((kind) => [kind.model, kind.label] as const)]),
  }
}

const TIERS = ['light', 'standard', 'heavy', 'extreme']
const requestIcon = (name: string) => {
  const tier = name.replace(/^freemodels-/, '')
  return TIERS.some((item) => item === tier) ? `t-${tier}` : 'models'
}

function requests(item: ResultCounts, name: string, icon: string): Bar {
  const value = item.answered + item.failed + item.stopped
  const note = [item.failed && `${number(item.failed)} failed`, item.stopped && `${number(item.stopped)} stopped`].filter(Boolean).join(', ')
  return { name, icon, value, text: number(value), note: note || 'All answered' }
}

export const speedBar = (name: string, icon: string, where: string, speed: AnalysisSpeed): Bar => ({
  name, icon, value: speed.typical ?? 0, text: duration(speed.typical),
  note: [where, `slow ${duration(speed.slow)}`, `${number(speed.count)} answers`].filter(Boolean).join(' · '),
})
function timed(item: AnalysisModel & AnalysisSpeed): Bar {
  const { name, where, icon } = modelBar(item)
  return speedBar(name, icon, where, item)
}

export function barsOf(kind: ListKind, { traffic, speed, reliability, tokens }: AnalysisData, names: Names): Bar[] {
  switch (kind) {
    case 'models': return traffic.models.map((item) => requests(item, names.models.get(item.name) ?? (item.name || 'No model named'), requestIcon(item.name)))
    case 'clients': return traffic.clients.map((item) => requests(item, names.clients.get(item.name) ?? `Deleted key (${item.name})`, 'keys'))
    case 'fastest': return speed.fastest.map(timed)
    case 'slowest': return speed.slowest.map(timed)
    case 'failing': return reliability.models.map((item) => {
      const { name, where, icon } = modelBar(item)
      return { name, icon, value: item.failed, text: number(item.failed), note: `${where} · of ${number(item.tried)} ${item.tried === 1 ? 'try' : 'tries'}` }
    })
    case 'tokens': return tokens.models.map((item) => {
      const { name, where, icon } = modelBar(item)
      const value = item.input + item.cached + item.output
      return { name, icon, value, text: number(value), note: `${where} · ${number(item.input)} input · ${number(item.cached)} cached · ${number(item.output)} output` }
    })
  }
}
