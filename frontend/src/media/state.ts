import type { MediaKind, MediaModel } from '../api/api'
import { providerLabel } from '../dashboard/util'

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

/** FreeLLMAPI's "auto" is not a model: it picks one itself. */
export const modelName = (model: Pick<MediaModel, 'router' | 'model_id'>) => model.model_id === 'auto' ? `Picked by ${providerLabel(model.router)}` : model.model_id
