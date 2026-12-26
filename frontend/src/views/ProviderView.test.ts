import { flushPromises } from '@vue/test-utils'
import { expect, test } from 'vitest'
import { fakeTransport } from '../api/fake'
import { open } from './testing'

test('a provider page frames, proxies, reports a dead provider and refuses an unknown one', async () => {
  const overview = await fakeTransport().getOverview()
  for (const provider of overview.providers) provider.healthy = provider.id !== 'freellmapi'
  const getOverview = async () => overview
  const port = overview.providers.find((provider) => provider.id === 'omniroute')!.port
  const { page, router } = await open('/dashboard/omniroute', { getOverview })
  expect(page.find('iframe').attributes('src')).toBe(`http://localhost:${port}/`)
  await router.push('/dashboard/freeclaudecode')
  await flushPromises()
  expect(page.find('iframe').attributes('src')).toBe('http://localhost:3000/admin')
  await router.push('/dashboard/freellmapi')
  await flushPromises()
  expect(page.find('iframe').exists()).toBe(false)
  expect(page.text()).toContain('is not answering')
  await router.push('/dashboard/constructor')
  await flushPromises()
  expect(page.text()).toContain('Page not found')
})
