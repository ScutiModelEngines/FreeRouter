import { flushPromises } from '@vue/test-utils'
import { beforeEach, expect, test, vi } from 'vitest'
import type { AuthState, Transport } from './api/api'
import { fakeTransport } from './api/fake'

const OUT: AuthState = { setup: false, signed_in: false }
const IN: AuthState = { setup: false, signed_in: true }

beforeEach(() => {
  vi.resetModules() // the router keeps the session state in its module
  localStorage.clear()
  sessionStorage.clear()
})

async function start(address: string, state: AuthState, changes: Partial<Transport> = {}) {
  history.replaceState(null, '', address)
  const session = { state }
  const api: Transport = { ...fakeTransport(), getAuth: async () => session.state, logout: async () => {}, ...changes }
  const module = await import('./router')
  const router = module.createAppRouter(api, '/')
  const go = async (path: string) => {
    await router.push(path)
    return router.currentRoute.value.fullPath
  }
  return { ...module, router, api, session, go }
}

test('signed out: every page leads to login and back to the page asked for', async () => {
  const { go, session } = await start('/', OUT)
  expect(await go('/models?tier=heavy')).toBe('/login?next=/models?tier=heavy')
  session.state = IN
  expect(await go('/models?tier=heavy')).toBe('/models?tier=heavy')
  await go('/keys')
  expect(await go('/login?next=/models?tier%3Dheavy')).toBe('/models?tier=heavy')
})

test('next never leads outside the app or to an unknown page', async () => {
  const bad = ['//evil.invalid', 'https://evil.invalid', '/\\evil.invalid', '/nope', '/login', '/setup', '/dashboard/nobody']
  const { go, session } = await start('/', OUT)
  for (const next of bad) expect(await go('/login?next=' + encodeURIComponent(next)), next).toBe('/login')
  session.state = IN
  for (const next of bad) {
    await go('/models')
    expect(await go('/login?next=' + encodeURIComponent(next)), next).toBe('/dashboard')
  }
})

test('first run leads to setup, and setup is closed afterwards', async () => {
  const { go, session } = await start('/', { setup: true, signed_in: false })
  expect(await go('/keys')).toBe('/setup')
  expect(await go('/login')).toBe('/setup')
  session.state = IN
  expect(await go('/login')).toBe('/dashboard')
  expect(await go('/setup')).toBe('/dashboard')
})

test('a server that does not answer shows a retry, not the login page', async () => {
  const { go, failed } = await start('/', IN, { getAuth: async () => { throw new Error('No answer.') } })
  await go('/models')
  expect(failed.value).toEqual({ to: '/models', message: 'No answer.' })
})

test('several refused calls lead to login once', async () => {
  const { go, router, session, sessionEnded } = await start('/', IN)
  await go('/models')
  session.state = OUT
  const replace = vi.spyOn(router, 'replace')
  sessionEnded(router)
  sessionEnded(router)
  await vi.waitFor(async () => { await flushPromises(); expect(router.currentRoute.value.fullPath).toBe('/login?next=/models') })
  expect(replace).toHaveBeenCalledTimes(1)
})

test('sign out clears saved data but keeps the sidebar state; a failed one keeps the session', async () => {
  const logout = vi.fn().mockRejectedValueOnce(new Error('No answer.')).mockResolvedValue(undefined)
  const { go, router, api, session, signOut } = await start('/', IN, { logout })
  await go('/models')
  localStorage.setItem('freerouter.sidebar', '1')
  localStorage.setItem('other', '1')
  sessionStorage.setItem('freerouter.models', '1')
  await expect(signOut(api, router)).rejects.toThrow('No answer.')
  expect(router.currentRoute.value.path).toBe('/models')
  session.state = OUT
  await signOut(api, router)
  expect(router.currentRoute.value.path).toBe('/login')
  expect([localStorage.getItem('freerouter.sidebar'), localStorage.getItem('other'), sessionStorage.length]).toEqual(['1', '1', 0])
})

test('demo mode stays on while moving between pages', async () => {
  const { go } = await start('/?fake=1', IN)
  expect(await go('/models')).toBe('/models?fake=1')
})
