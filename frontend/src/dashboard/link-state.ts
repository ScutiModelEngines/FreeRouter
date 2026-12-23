import type { Connection } from '../api/api'

export interface LinkTest { busy: boolean; ok: boolean; message: string }
export interface LinkState { text: string; tone: 'ok' | 'idle' | 'busy' | 'fail' }

/** `healthy` is undefined until the first health answer. A finished test says more than the health check, so it wins. */
export function linkState(connection: Connection, healthy: boolean | null | undefined, test?: LinkTest): LinkState {
  if (test?.busy) return { text: 'Testing', tone: 'busy' }
  if (connection.needs_key && !connection.has_key) return { text: 'Needs a key', tone: 'idle' }
  if (test) return test.ok ? { text: 'Connected', tone: 'ok' } : { text: 'Test failed', tone: 'fail' }
  if (healthy === undefined) return { text: 'Checking', tone: 'busy' }
  if (healthy === null) return { text: 'Not tested', tone: 'idle' }
  return healthy ? { text: 'Online', tone: 'ok' } : { text: 'Down', tone: 'fail' }
}
