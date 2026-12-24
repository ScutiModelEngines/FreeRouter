import type { MediaKindId } from '../api/api'

export interface SampleField { name: string; label: string; value: string; rows?: number }
interface Sample {
  /** The line on the empty page. */
  ask: string
  fields: SampleField[]
  /** The file types to pick from, for a kind that takes a file. */
  file?: string
  body(values: Record<string, string>): Record<string, unknown>
}
/** What a test shows: words, or something to look at or listen to. */
export interface Shown { text?: string; image?: string; audio?: string; video?: string; link?: string }

const lines = (text: string) => text.split('\n').map((line) => line.trim()).filter(Boolean)

export const SAMPLES: Record<MediaKindId, Sample> = {
  embedding: { ask: 'Turn text into numbers', fields: [{ name: 'input', label: 'Text', value: 'A quick brown fox.', rows: 3 }], body: ({ input }) => ({ input }) },
  rerank: { ask: 'Sort texts by how well they answer',
    fields: [{ name: 'query', label: 'Question', value: 'What do cats eat?' },
      { name: 'documents', label: 'Texts, one per line', value: 'Cats eat meat.\nParis is in France.\nDogs bark.', rows: 5 }],
    body: ({ query, documents }) => ({ query, documents: lines(documents) }),
  },
  speech: { ask: 'What should it say?',
    fields: [{ name: 'input', label: 'Text to say', value: 'Hello from FreeRouter.', rows: 3 }, { name: 'voice', label: 'Voice', value: 'alloy' }],
    body: ({ input, voice }) => ({ input, voice }),
  },
  transcription: { ask: 'Turn speech into text', fields: [], file: 'audio/*', body: () => ({}) },
  image: { ask: 'What should it draw?', fields: [{ name: 'prompt', label: 'Describe the image', value: 'A lighthouse at sunset, watercolour', rows: 3 }], body: ({ prompt }) => ({ prompt }) },
  video: { ask: 'What should it film?', fields: [{ name: 'prompt', label: 'Describe the video', value: 'Waves on a quiet beach', rows: 3 }], body: ({ prompt }) => ({ prompt }) },
  decision: { ask: 'Get a yes or no',
    fields: [{ name: 'state', label: 'Situation', value: 'My order arrived broken, I want my money back.', rows: 3 },
      { name: 'question', label: 'Yes or no question', value: 'Does the customer ask for a refund?' }],
    body: ({ state, question }) => ({ state, questions: { answer: { type: 'noul', instructions: question } } }),
  },
  ocr: { ask: 'Read the text in a picture', fields: [], file: 'image/*,application/pdf', body: () => ({}) },
  search: { ask: 'What do you want to find?', fields: [{ name: 'query', label: 'Search for', value: 'Latest stable Python release' }], body: ({ query }) => ({ query }) },
}

type Json = Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any

function fromJson(kind: MediaKindId, data: Json, body: Record<string, unknown>): Shown {
  const first = Array.isArray(data.data) ? data.data[0] : undefined
  if (kind === 'embedding' && Array.isArray(first?.embedding)) return { text: `One vector of ${first.embedding.length} numbers.` }
  if (kind === 'rerank' && Array.isArray(data.results)) {
    const documents = body.documents as string[]
    return { text: data.results.map((item: Json) => `${Number(item.relevance_score).toFixed(3)}  ${documents[item.index]}`).join('\n') }
  }
  if (kind === 'search' && Array.isArray(data.results)) {
    return { text: data.results.map((item: Json) => `${item.title}\n${item.url}\n${item.snippet}`).join('\n\n') }
  }
  if (first?.b64_json) return kind === 'video' ? { video: `data:video/mp4;base64,${first.b64_json}` } : { image: `data:image/png;base64,${first.b64_json}` }
  if (typeof first?.url === 'string') return first.url.startsWith('data:image/') ? { image: first.url } : /^https?:/.test(first.url) ? { link: first.url } : {}
  if (typeof data.text === 'string') return { text: data.text || 'No words were found.' }
  return { text: JSON.stringify(data.answers ?? data, null, 2) }
}

/** The caller revokes a blob: address when it is done with it. */
export async function shown(kind: MediaKindId, blob: Blob, body: Record<string, unknown>): Promise<Shown> {
  if (blob.type.startsWith('application/json')) return fromJson(kind, JSON.parse(await blob.text()), body)
  if (blob.type.startsWith('text/')) return { text: await blob.text() }
  if (kind === 'speech' || kind === 'video') return { [kind === 'video' ? 'video' : 'audio']: URL.createObjectURL(blob) }
  return { text: `The provider sent ${blob.type || 'an unknown file'}, which cannot be shown here.` }
}
