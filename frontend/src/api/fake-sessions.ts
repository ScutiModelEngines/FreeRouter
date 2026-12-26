// Demo records and automatic probes of ?fake=1.
import { ApiError } from './http'
import type { AutoProbeStatus, SessionDetail, SessionRow, SessionTurn, Transport, TurnLabel } from './types'

type Records = Pick<Transport, 'getAutoProbe' | 'putAutoProbe' | 'listSessions' | 'getSession' | 'labelTurn'
  | 'deleteSession' | 'sessionsExportUrl' | 'getSessionSettings' | 'putSessionSettings'>

export function fakeRecords(): Records {
  const now = Math.floor(Date.now() / 1000)
  const copy = <T>(value: T): T => structuredClone(value)
  const turn = (id: string, at: number, fields: Partial<SessionTurn> = {}): SessionTurn => ({
    id, at, public_model: 'freemodels-standard', status: 200, error: null,
    attempts: [{ router: 'freellmapi', model_id: 'demo/alpha', upstream_id: 'demo', outcome: 'answered', ms: 1300 }],
    reported_model: 'alpha-1', first_ms: 420, total_ms: 1300, usage: { input_tokens: 812, output_tokens: 96 },
    label: null, note: null, system: 'You are a coding assistant.', tools: ['Read', 'Bash'],
    new_messages: [{ role: 'user', content: 'Why does <b>this</b> test fail?' }],
    response: { content: [{ type: 'text', text: 'Demo answer.' }, { type: 'tool_use', name: 'Read', input: { file_path: 'a.py' } }] },
    ...fields,
  })
  let sessions: SessionDetail[] = Array.from({ length: 12 }, (_, index) => ({
    id: `demo-session-${index}`, client: 'laptop', session_id: `demo-${index}`, started_at: now - 3600 - 21600 * index - 600,
    last_at: now - 3600 - 21600 * index, turns: 0, errors: 0, models: [], labels: { good: 0, bad: 0, wrong_model: 0 },
    items: index > 1 ? [turn(`t${index + 2}`, now - 3600 - 21600 * index)] : index ? [turn('t3', now - 25200, {
      status: 502, error: 'No route answered.', response: null, reported_model: null, first_ms: null, usage: null,
      attempts: [{ router: 'omniroute', model_id: 'demo/beta', upstream_id: 'demo', outcome: 'timeout', ms: 120000 }],
    })] : [turn('t1', now - 3700), turn('t2', now - 3600, {
      new_messages: [{ role: 'user', content: [{ type: 'tool_result', content: 'def f(): pass' }, { type: 'image', source: {} }] }],
    })],
  }))
  const row = ({ items, ...session }: SessionDetail): SessionRow => ({
    ...session, turns: items.length, errors: items.filter((item) => item.status >= 400).length,
    models: [...new Set(items.map((item) => item.public_model))],
    labels: items.reduce((all, item) => (item.label ? { ...all, [item.label]: all[item.label] + 1 } : all),
      { good: 0, bad: 0, wrong_model: 0 } as Record<TurnLabel, number>),
  })
  const find = (id: string) => {
    const found = sessions.find((item) => item.id === id)
    if (!found) throw new ApiError('Unknown session.', 404)
    return found
  }
  let probe: AutoProbeStatus = {
    enabled: true, daily_requests: 100, used_today: 6,
    results: [{ router: 'freellmapi', model_id: 'demo/alpha', passed: true, error: null, first_ms: 420, total_ms: 1300, at: now - 900 }],
  }
  let limit = 20

  return {
    async getAutoProbe() { return copy(probe) },
    async putAutoProbe(enabled, dailyRequests) {
      probe = { ...probe, enabled, daily_requests: dailyRequests }
      return copy(probe)
    },
    async listSessions({ label, provider }) {
      const match = sessions.filter((session) => session.items.some((item) => !label || item.label === label)
        && session.items.some((item) => !provider || item.attempts.some((attempt) => attempt.router === provider)))
      return { sessions: copy(match.map(row)), next: null }
    },
    async getSession(id) {
      const session = find(id)
      return copy({ ...row(session), items: session.items })
    },
    async labelTurn(turnId, label, note) {
      const item = sessions.flatMap((session) => session.items).find((entry) => entry.id === turnId)
      if (!item) throw new ApiError('Unknown turn.', 404)
      Object.assign(item, { label, note: label ? note || null : null })
    },
    async deleteSession(id) {
      find(id)
      sessions = sessions.filter((item) => item.id !== id)
    },
    sessionsExportUrl: () => 'data:application/x-ndjson,%7B%22demo%22%3Atrue%7D%0A',
    async getSessionSettings() { return { limit_gb: limit, used_bytes: 48_500_000, dropped: 0 } },
    async putSessionSettings(limitGb) {
      limit = limitGb
      return { limit_gb: limit, used_bytes: 48_500_000, dropped: 0 }
    },
  }
}
