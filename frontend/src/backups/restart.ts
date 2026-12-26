import { ApiError, UnauthorizedError } from '../api/api'
import type { Transport } from '../api/api'

const EVERY = 1000
const PATIENCE = 90_000

/** Resolves when FreeRouter answers from a start other than `boot`. While it is down, every call fails. */
export async function restarted(api: Transport, boot: string): Promise<void> {
  const end = Date.now() + PATIENCE
  while (Date.now() < end) {
    await new Promise((resolve) => setTimeout(resolve, EVERY))
    try {
      if ((await api.listBackups(AbortSignal.timeout(5000))).boot !== boot) return
    } catch (error) {
      if (error instanceof UnauthorizedError) throw error
    }
  }
  throw new ApiError('FreeRouter has not come back yet. Reload the page in a minute, then look at the server log.', 0)
}
