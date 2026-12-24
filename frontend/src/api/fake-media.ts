// The Media page of ?fake=1.
import { ApiError } from './http'
import type { MediaKind, MediaKindId, MediaModel, Transport } from './types'

const auto: MediaModel = { router: 'freellmapi', model_id: 'auto', free: true }
const omni = (model_id: string, free = true): MediaModel => ({ router: 'omniroute', model_id, free })
const now = Math.floor(Date.now() / 1000)
const DOT = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='

const MODELS: Record<MediaKindId, MediaModel[]> = {
  embedding: ['bge-m3', 'gemini-embedding-001', 'embed-v4.0'].map((model_id) => ({ router: 'freellmapi', model_id, free: true })),
  rerank: [auto, omni('demo/rerank-small')],
  speech: [auto, omni('demo/voice-1')],
  transcription: [auto],
  image: [auto, ...Array.from({ length: 70 }, (_, n) => omni(`demo/image-${n + 1}`, n < 20))],
  video: [auto],
  decision: [auto, omni('demo/decide', false)],
  ocr: [omni('mistral/mistral-ocr-latest', false)],
  search: [omni('auto'), auto],
}
const NAMES: [MediaKindId, string, string][] = [
  ['embedding', 'Embeddings', '/v1/embeddings'], ['rerank', 'Rerank', '/v1/rerank'], ['speech', 'Text to speech', '/v1/audio/speech'],
  ['transcription', 'Transcription', '/v1/audio/transcriptions'], ['image', 'Images', '/v1/images/generations'],
  ['video', 'Video', '/v1/videos/generations'], ['decision', 'Decisions', '/v1/systemone'], ['ocr', 'OCR', '/v1/ocr'],
  ['search', 'Web search', '/v1/search'],
]

export function fakeMedia(): Pick<Transport, 'getMedia' | 'getMediaModels' | 'putMediaModel' | 'testMedia'> {
  const chosen = new Map<MediaKindId, MediaModel>()
  const last = new Map<MediaKindId, MediaKind['last']>([
    ['speech', { at: now - 240, ok: true, router: 'freellmapi', model_id: 'auto', ms: 1840, message: null }],
    ['video', { at: now - 60, ok: false, router: 'freellmapi', model_id: 'auto', ms: 900, message: 'FreeLLMAPI rate or usage limit exhausted.' }],
  ])
  const view = ([id, label, path]: (typeof NAMES)[number]): MediaKind => {
    const pick = chosen.get(id), one = id === 'embedding', models = MODELS[id]
    const current = pick ?? (one ? undefined : models.find((model) => model.free))
    const state = !current ? 'choose' : id === 'video' ? 'resting' : 'ready'
    return {
      id, label, path, model: `freemodels-${id}`, state, one_model: one, options: models.length, free: models.filter((model) => model.free).length,
      chosen: pick ?? null, current: current ?? null, resting_until: state === 'resting' ? now + 1500 : null, last: last.get(id) ?? null,
    }
  }
  const kinds = () => NAMES.map(view)
  return {
    async getMedia() { return { kinds: kinds() } },
    async getMediaModels(id) { return { models: MODELS[id] } },
    async putMediaModel(id, model) {
      const found = MODELS[id].find((item) => item.router === model?.router && item.model_id === model.model_id)
      if (found) chosen.set(id, found)
      else chosen.delete(id)
      return kinds().find((kind) => kind.id === id)!
    },
    async testMedia(id) {
      await new Promise((resolve) => setTimeout(resolve, 600))
      if (id === 'video') throw new ApiError('FreeLLMAPI rate or usage limit exhausted; no other route was available.', 429)
      const answers: Partial<Record<MediaKindId, object>> = {
        embedding: { data: [{ embedding: Array(1024).fill(0) }] }, image: { data: [{ b64_json: DOT }] },
        rerank: { results: [{ index: 0, relevance_score: 0.98 }, { index: 2, relevance_score: 0.11 }] }, decision: { answers: { answer: { value: true } } },
        search: { results: [{ title: 'Demo page', url: 'https://example.com/', snippet: 'Demo: a line from the page.' }] },
      }
      last.set(id, { at: Date.now() / 1000, ok: true, router: 'freellmapi', model_id: 'auto', ms: 600, message: null })
      return { blob: new Blob([JSON.stringify(answers[id] ?? { text: 'Demo: the words of the file.' })], { type: 'application/json' }), provider: 'freellmapi' }
    },
  }
}
