import { flushPromises } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { ApiError } from '../api/api'
import type { Overview } from '../api/api'
import { fakeTransport } from '../api/fake'
import { when } from '../dashboard/util'
import { problems } from '../notifications/problems'
import { open } from './testing'

test('dashboard tiles link to their provider, unknown numbers are words, a failed refresh keeps the data', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const overview = await fakeTransport().getOverview()
  overview.providers[0].available = null
  let calls = 0
  const { page } = await open('/dashboard', {
    getOverview: async () => { if (calls++) throw new ApiError('gone', 500); return overview },
  })
  expect(page.findAll('a.tile').map((tile) => tile.attributes('href')))
    .toEqual(overview.providers.map((provider) => `/dashboard/${provider.id}`))
  expect(page.find('a.tile').text()).toContain('Usable routesNo data')
  await vi.advanceTimersByTimeAsync(15_000)
  await flushPromises()
  expect(calls).toBe(2)
  expect(problems.value).toMatchObject([{ text: 'gone', stale: true }])
  expect(page.findAll('a.tile')).toHaveLength(overview.providers.length)
  page.unmount()
  await vi.advanceTimersByTimeAsync(60_000)
  expect(calls).toBe(2)
})

test('the dashboard warns about a provider that stays down', async () => {
  const { page } = await open('/dashboard')
  expect(page.findAll('.down a').map((link) => link.attributes('href'))).toEqual(['/dashboard/omniroute'])
  expect(page.find('.down').text()).toContain('OmniRoute is down. Checks started to fail 2 hours ago.')
  page.unmount()
  const overview = await fakeTransport().getOverview()
  const { page: fine } = await open('/dashboard', { getOverview: async () => ({ ...overview, providers: overview.providers.map((item) => ({ ...item, down_since: null })) }) })
  expect(fine.find('.down').exists()).toBe(false)
})

test('the dashboard shows every provider and its labels while loading, then five routes per list', async () => {
  let answer!: (overview: Overview) => void
  const overview = await fakeTransport().getOverview()
  const { page } = await open('/dashboard', { getOverview: () => new Promise<Overview>((resolve) => { answer = resolve }) }, false)
  expect(page.findAll('a.tile').map((tile) => tile.attributes('href'))).toEqual(overview.providers.map((provider) => `/dashboard/${provider.id}`))
  expect(page.find('a.tile').text()).toContain('Usable routes')
  expect(page.find('a.tile .dash-value').exists()).toBe(true)
  answer(overview)
  await vi.waitFor(() => expect(page.find('.dash-value').exists()).toBe(false))
  expect(page.findAll('.dash-panels section:not(.keys) .brief-list').map((list) => list.findAll('li').length)).toEqual([5, 5])
  expect(page.get('.dash-panels .brief-list li').element.textContent).toBe(overview.recent_routes[0].model + when(overview.recent_routes[0].last_used_at))
  expect(page.text()).toContain('Smart tiers')
  expect(page.findAll('.dash-panels section:not(.keys) a.icon-button').map((link) => link.attributes('href'))).toEqual(['/routes', '/routes/cooldowns'])
})
