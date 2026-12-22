export class ApiError extends Error {
  /** `status` 0: the server was not reached. */
  constructor(message: string, readonly status: number) {
    super(message)
    this.name = 'ApiError'
  }
}

/** The admin session is missing or over. */
export class UnauthorizedError extends ApiError {
  constructor(message: string) {
    super(message, 401)
    this.name = 'UnauthorizedError'
  }
}

// A 401 from these means a wrong password or setup code, which the page shows.
const SIGN_IN = ['auth/login', 'auth/setup']

export interface RequestOptions { method?: string; body?: unknown; signal?: AbortSignal }

function unreadable(error: unknown, message: string, status: number): unknown {
  return error instanceof DOMException && error.name === 'AbortError' ? error : new ApiError(message, status)
}

export async function request<T>(path: string, { method = 'GET', body, signal }: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (method !== 'GET') headers['X-FreeRouter-UI'] = '1'
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  let response: Response
  try {
    // Relative, so the page's <base href> applies.
    response = await fetch('api/' + path, { method, headers, signal, body: body === undefined ? undefined : JSON.stringify(body) })
  } catch (error) {
    throw unreadable(error, 'FreeRouter could not be reached.', 0)
  }
  if (response.status === 204) return undefined as T
  let data: unknown
  try {
    data = await response.json()
  } catch (error) {
    if (response.status === 401 && !SIGN_IN.includes(path)) throw new UnauthorizedError('Sign in again.')
    throw unreadable(error, `The server sent an answer that could not be read (HTTP ${response.status}).`, response.status)
  }
  if (!response.ok) {
    const message = (data as { error?: { message?: string } } | null)?.error?.message || `Request failed (${response.status}).`
    if (response.status === 401 && !SIGN_IN.includes(path)) throw new UnauthorizedError(message)
    throw new ApiError(message, response.status)
  }
  return data as T
}
