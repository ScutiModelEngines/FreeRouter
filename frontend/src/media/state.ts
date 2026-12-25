import type { MediaKind, MediaModel } from '../api/api'
import { providerLabel, relative } from '../dashboard/util'

const time = (seconds: number) => new Date(seconds * 1000).toLocaleTimeString(undefined, { timeStyle: 'short' })

export function stateOf(kind: MediaKind): { text: string; dot: string } {
  switch (kind.state) {
    case 'ready': return { text: 'Ready', dot: 'ok' }
    case 'resting': return { text: kind.resting_until ? `Resting until ${time(kind.resting_until)}` : 'Resting', dot: 'fail' }
    case 'choose': return { text: 'Choose a model', dot: '' }
    case 'missing': return { text: 'Chosen model is gone', dot: 'fail' }
    default: return { text: 'No provider offers it', dot: '' }
  }
}

const GROUPS: { title: string; states: MediaKind['state'][] }[] = [
  { title: 'Needs setup', states: ['choose', 'missing'] },
  { title: 'Available', states: ['ready'] },
  { title: 'Unavailable', states: ['resting', 'none'] },
]
/** What waits for the user comes first. Empty groups are left out. */
export const groupsOf = (kinds: MediaKind[]) => GROUPS
  .map(({ title, states }) => ({ title, kinds: kinds.filter((kind) => states.includes(kind.state)) }))
  .filter((group) => group.kinds.length)

export function lastUse({ last }: MediaKind): string {
  if (!last) return 'Not used since the last restart'
  return last.ok ? `${(last.ms / 1000).toFixed(1)} s, ${relative(last.at)}` : `Failed ${relative(last.at)}`
}

/** FreeLLMAPI's "auto" is not a model: it picks one itself. */
export const modelName = (model: Pick<MediaModel, 'router' | 'model_id'>) => model.model_id === 'auto' ? `Picked by ${providerLabel(model.router)}` : model.model_id
