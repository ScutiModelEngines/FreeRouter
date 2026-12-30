import type { InjectionKey } from 'vue'
import { ApiError, request, requestEvents, requestFile, UnauthorizedError } from './http'
import type { RequestOptions } from './http'
import type { BenchmarkSummary, ChatMessage, ChatProgress, Transport } from './types'

export { ApiError, UnauthorizedError } from './http'
export type * from './types'

export const transportKey: InjectionKey<Transport> = Symbol('transport')

const part = encodeURIComponent

type ChatEvent = { type: 'content_block_delta'; delta: { text?: string } } | { type: 'route' } & ChatProgress
  | { type: 'error'; error: { message: string } } | { type: 'message_stop' }

async function chat(path: string, body: { model: string; messages: ChatMessage[] }, onText: (text: string) => void, onProgress: (progress: ChatProgress) => void, signal?: AbortSignal) {
  for await (const event of requestEvents<ChatEvent>(path, { method: 'POST', body, signal })) {
    if (event.type === 'content_block_delta') onText(event.delta.text ?? '')
    else if (event.type === 'route') onProgress(event)
    else if (event.type === 'error') throw new ApiError(event.error.message, 502)
    else if (event.type === 'message_stop') return
  }
  throw new ApiError('The answer broke off.', 0)
}

/** `onUnauthorized` runs on every UnauthorizedError, before the caller sees it. */
export function httpTransport(onUnauthorized?: () => void): Transport {
  async function call<T>(path: string, options: RequestOptions = {}, ask: (path: string, options: RequestOptions) => Promise<T> = request): Promise<T> {
    try {
      return await ask(path, options)
    } catch (error) {
      if (error instanceof UnauthorizedError) onUnauthorized?.()
      throw error
    }
  }
  const get = <T>(path: string, signal?: AbortSignal) => call<T>(path, { signal })
  const post = <T>(path: string, body?: unknown, signal?: AbortSignal) => call<T>(path, { method: 'POST', body, signal })
  const put = <T>(path: string, body: unknown) => call<T>(path, { method: 'PUT', body })
  const remove = <T>(path: string) => call<T>(path, { method: 'DELETE' })

  return {
    chat: (model, messages, onText, onProgress, signal) => call('playground/chat', {}, (path) => chat(path, { model, messages }, onText, onProgress, signal)),

    // The minutes ahead of UTC, so days start at the viewer's midnight.
    getAnalysis: (range, signal, full) => get(`analysis?range=${range}&offset=${-new Date().getTimezoneOffset()}${full ? '&full=1' : ''}`, signal),

    getMedia: (signal) => get('media', signal),
    getMediaModels: (kind, signal) => get(`media/${kind}/models`, signal),
    putMediaModel: (kind, model) => put('media/' + kind, { model }),
    testMedia: (kind, body, signal) => call(`media/${kind}/test`, { method: 'POST', body, signal }, requestFile),

    getAutoProbe: (signal) => get('autoprobe', signal),
    putAutoProbe: (enabled, dailyRequests) => put('autoprobe', { enabled, daily_requests: dailyRequests }),

    listSessions: (filter, signal) => {
      const query = new URLSearchParams(Object.entries(filter).filter(([, value]) => value)).toString()
      return get('sessions' + (query && '?' + query), signal)
    },
    getSession: (id, signal) => get('sessions/' + part(id), signal),
    labelTurn: (turnId, label, note) => put(`sessions/turns/${part(turnId)}/label`, { label, note }),
    deleteSession: (id) => remove('sessions/' + part(id)),
    // Relative, so the page's <base href> applies.
    sessionsExportUrl: (labelledOnly) => 'api/sessions/export' + (labelledOnly ? '?labelled=1' : ''),
    getSessionSettings: (signal) => get('sessions/settings', signal),
    putSessionSettings: (limitGb) => put('sessions/settings', { limit_gb: limitGb }),

    getAuth: (signal) => get('auth', signal),
    setup: (code, password) => post('auth/setup', { code, password }),
    login: (password) => post('auth/login', { password }),
    logout: () => post('auth/logout'),

    listClients: (signal) => get('clients', signal),
    createClient: (fields) => post('clients', fields),
    updateClient: (id, changes) => put('clients/' + part(id), changes),
    rotateClient: (id) => post(`clients/${part(id)}/rotate`),
    deleteClient: (id) => remove('clients/' + part(id)),

    listConnections: (signal) => get('connections', signal),
    saveConnection: (id, fields) => put('connections/' + part(id), fields),
    addAccount: (id, fields) => post(`connections/${part(id)}/accounts`, fields),
    removeAccount: (id, accountId) => remove(`connections/${part(id)}/accounts/${part(accountId)}`),
    testConnection: (id, signal) => post(`connections/${part(id)}/test`, undefined, signal),
    getUpdates: (signal) => get('updates', signal),
    checkUpdates: () => post('updates/check'),
    installUpdate: (id) => post(`updates/${part(id)}/install`),
    setAutoUpdate: (id, auto) => put('updates/' + part(id), { auto }),

    listBackups: (signal) => get('backups', signal),
    makeBackup: () => post('backups'),
    deleteBackups: (names) => post('backups/delete', { names }),
    downloadBackup: async (name, password) => (await call(`backups/${part(name)}/download`, { method: 'POST', body: { password } }, requestFile)).blob,
    restoreBackup: (name) => post(`backups/${part(name)}/restore`),
    restoreBackupFile: (file) => post('backups/restore', file),

    getOverview: (signal) => get('overview', signal),

    getNotifications: (signal) => get('notifications', signal),
    putNotifications: (at, clear) => put('notifications', { at, clear }),

    getFreeModels: (includeDisabled, signal, cached) => get(`freemodels?unavailable=${+!!includeDisabled}&cached=${+!!cached}`, signal),
    getFreeModelsChoices: (signal) => get('freemodels/choices', signal),
    getFreeModelsAdmin: (signal) => get('freemodels/admin', signal),
    putFreeModelsAdmin: (email, password) => put('freemodels/admin', { email, password }),
    enableFreeModelsRoute: (router, modelId) => post('freemodels/enable', { router, model_id: modelId }),
    putFreeModelsPinned: (id, pinned) => put('freemodels/pinned', { id, pinned }),
    moveFreeModels: (what, to) => put('freemodels/name', { ...what, to }),
    putFreeModelsTier: (id, tier) => put('freemodels/tier', { id, tier }),
    putFreeModelsEvidence: (evidence) => put('freemodels/evidence', evidence),
    stopFreeModelsRoute: (route, stopped) => put('freemodels/stopped', { ...route, stopped }),
    renewFreeModelsEvidence: () => post('freemodels/evidence/renew', {}),
    previewFreeModelsBenchmark: (routes, maxRequests, timeoutSeconds, options, signal) =>
      post('freemodels/benchmark/preview', {
        // The server refuses a route with any other field.
        routes: routes.map(({ router, model_id, upstream_id }) => ({ router, model_id, upstream_id })),
        max_requests: maxRequests,
        timeout_seconds: timeoutSeconds,
        ...options,
      }, signal),
    listFreeModelsBenchmarks: async (signal) => (await get<{ runs: BenchmarkSummary[] }>('freemodels/benchmark', signal)).runs,
    startFreeModelsBenchmark: (previewId) => post('freemodels/benchmark', { preview_id: previewId }),
    getActiveFreeModelsBenchmark: (signal, since) => get('freemodels/benchmark/active' + (since ? `?since=${since}` : ''), signal),
    getFreeModelsBenchmark: (id, signal, since) => get('freemodels/benchmark/' + part(id) + (since ? `?since=${since}` : ''), signal),
    cancelFreeModelsBenchmark: (id) => remove('freemodels/benchmark/' + part(id)),
    continueFreeModelsBenchmark: (id) => post('freemodels/benchmark/' + part(id) + '/continue'),
  }
}

/** Call once at start. `?fake=1` loads the demo data, which stays out of the main bundle. */
export async function loadTransport(onUnauthorized?: () => void): Promise<Transport> {
  if (new URLSearchParams(location.search).get('fake') === '1') return (await import('./fake')).fakeTransport()
  return httpTransport(onUnauthorized)
}
