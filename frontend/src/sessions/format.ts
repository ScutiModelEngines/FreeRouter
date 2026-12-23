import type { SessionRow, TurnLabel } from '../api/api'

export const LABELS: [TurnLabel, string][] = [['good', 'Good'], ['bad', 'Bad'], ['wrong_model', 'Wrong model']]

export function size(bytes: number): string {
  if (bytes < 1e6) return `${Math.round(bytes / 1e3)} KB`
  return bytes < 1e9 ? `${(bytes / 1e6).toFixed(1)} MB` : `${(bytes / 1e9).toFixed(2)} GB`
}

export const turnCount = (turns: number) => `${turns} ${turns === 1 ? 'turn' : 'turns'}`
export const clock = (seconds: number) => new Date(seconds * 1000).toLocaleTimeString(undefined, { timeStyle: 'short' })

function dayTitle(seconds: number, now: Date): string {
  const date = new Date(seconds * 1000)
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1)
  if (date.toDateString() === now.toDateString()) return 'Today'
  if (date.toDateString() === yesterday.toDateString()) return 'Yesterday'
  return date.toLocaleDateString(undefined, { dateStyle: 'medium' })
}

/** Rows come newest first, so each day is one run of rows. */
export function byDay(rows: SessionRow[], now = new Date()): { title: string; rows: SessionRow[] }[] {
  const days: { title: string; rows: SessionRow[] }[] = []
  for (const row of rows) {
    const title = dayTitle(row.last_at, now)
    if (days[days.length - 1]?.title === title) days[days.length - 1].rows.push(row)
    else days.push({ title, rows: [row] })
  }
  return days
}

export interface Block { title: string; text: string }

const json = (value: unknown) => JSON.stringify(value, null, 2) ?? ''

/** Anthropic content (a string or a block list) as titled plain text. Recorded data, so nothing is assumed. */
export function blocks(content: unknown): Block[] {
  if (content == null) return []
  if (typeof content === 'string') return [{ title: '', text: content }]
  if (!Array.isArray(content)) return [{ title: '', text: json(content) }]
  return content.flatMap((part): Block[] => {
    const block = (part ?? {}) as Record<string, unknown>
    switch (block.type) {
      case 'text': return [{ title: '', text: String(block.text ?? '') }]
      case 'thinking': return [{ title: 'Thinking', text: String(block.thinking ?? '') }]
      case 'tool_use': return [{ title: `Tool call: ${block.name}`, text: json(block.input) }]
      case 'tool_result': {
        const title = block.is_error ? 'Tool result (error)' : 'Tool result'
        const inner = blocks(block.content)
        return inner.length ? inner.map((item) => ({ ...item, title: item.title || title })) : [{ title, text: '' }]
      }
      // The base64 data is not shown.
      case 'image': return [{ title: 'Image', text: '' }]
      default: return [{ title: String(block.type ?? 'Data'), text: json(part) }]
    }
  })
}
