import { flushPromises } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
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

test('the free models of OpenLLM are edited one on each line', async () => {
  const putOpenLlmFreeModels = vi.fn(async (_: string[]) => {})
  const { page } = await open('/dashboard/openllm', { putOpenLlmFreeModels })
  const field = page.get<HTMLTextAreaElement>('textarea[name=free_models]')
  expect(field.element.value).toBe('openllm/deepseek-v4.1-flash\nopenllm/qwen/qwen3.7-plus')
  expect(page.get<HTMLButtonElement>('.free-models button').element.disabled).toBe(true)
  await field.setValue('openllm/one \n\n openllm/two')
  await page.get('.free-models').trigger('submit')
  await flushPromises()
  expect(putOpenLlmFreeModels).toHaveBeenCalledExactlyOnceWith(['openllm/one', 'openllm/two'])
})
