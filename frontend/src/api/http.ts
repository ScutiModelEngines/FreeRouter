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

async function send(path: string, { method = 'GET', body, signal }: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = {}
  if (method !== 'GET') headers['X-FreeRouter-UI'] = '1'
  const raw = body instanceof FormData || body instanceof Blob // the browser sets its content type
  if (body !== undefined && !raw) headers['Content-Type'] = 'application/json'
  try {
    // Relative, so the page's <base href> applies.
    return await fetch('api/' + path, { method, headers, signal, body: body === undefined || raw ? body : JSON.stringify(body) })
  } catch (error) {
    throw unreadable(error, 'FreeRouter could not be reached.', 0)
  }
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return read<T>(path, await send(path, options))
}

/** An answer that can be a file; a failure is still JSON. */
export async function requestFile(path: string, options: RequestOptions): Promise<{ blob: Blob; provider: string | null }> {
  const response = await send(path, options)
  if (!response.ok) await read(path, response)
  try {
    return { blob: await response.blob(), provider: response.headers.get('x-freerouter-provider') }
  } catch (error) {
    throw unreadable(error, 'The answer broke off.', 0)
  }
}

/** The `data` of each event of a streamed answer; a failure before the stream is still JSON. */
export async function* requestEvents<T>(path: string, options: RequestOptions): AsyncGenerator<T> {
  const response = await send(path, options)
  if (!response.ok) await read(path, response)
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let rest = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return
      const lines = (rest + value).split('\n')
      rest = lines.pop()!
      for (const line of lines) if (line.startsWith('data: ')) yield JSON.parse(line.slice(6)) as T
    }
  } catch (error) {
    throw unreadable(error, 'The answer broke off.', 0)
  }
}

async function read<T>(path: string, response: Response): Promise<T> {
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
