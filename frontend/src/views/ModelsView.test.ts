import { flushPromises } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { fakeTransport } from '../api/fake'
import { open } from './testing'

test('the add button of the other named models opens the evidence form, which saves', async () => {
  const putFreeModelsEvidence = vi.fn(fakeTransport().putFreeModelsEvidence)
  const { page } = await open('/models', { putFreeModelsEvidence })
  expect(page.text()).not.toContain('Routes found per provider')
  const dialog = page.findAll('dialog').find((item) => item.text().includes('Add route evidence'))!
  expect(dialog.element.open).toBe(false)
  await page.find('button[aria-label="Add route evidence"]').trigger('click')
  await flushPromises()
  expect(dialog.element.open).toBe(true)
  await dialog.find('form').trigger('submit')
  expect(dialog.text()).toContain("Enter the route's model ID.")
  const [route] = (await fakeTransport().getFreeModels()).candidates
  await dialog.findAll('.menu button').find((item) => item.text() === 'FreeLLMAPI')!.trigger('click')
  expect(dialog.find('[aria-label="Provider: FreeLLMAPI"]').exists()).toBe(true)
  await dialog.findAll('.menu button').find((item) => item.text() === 'Light')!.trigger('click')
  await dialog.find('input[name=model_id]').setValue(route.model_id)
  await dialog.find('input[name=upstream_id]').setValue(route.upstream_id)
  await dialog.find('input[name=free_verified_until]').setValue(new Date(Date.now() + 172_800_000).toISOString().slice(0, 16))
  await dialog.find('form').trigger('submit')
  await vi.waitFor(() => expect(dialog.text()).toContain(`Evidence saved for ${route.model_id}.`))
  expect(putFreeModelsEvidence).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ router: 'freellmapi', tier: 'light' }))
})

test('the expired warning renews every assignment and goes away', async () => {
  const api = fakeTransport()
  const renewFreeModelsEvidence = vi.fn(api.renewFreeModelsEvidence)
  const { page } = await open('/models', { getFreeModels: api.getFreeModels, renewFreeModelsEvidence })
  const renew = () => page.findAll('button').find((button) => button.text() === 'Renew all, no expiry')
  await renew()!.trigger('click')
  await vi.waitFor(async () => { await flushPromises(); expect(renew()).toBeUndefined() })
  expect(renewFreeModelsEvidence).toHaveBeenCalledOnce()
})

test('models: a first visit starts with the last list of the server, a later one with the saved list', async () => {
  const api = fakeTransport()
  const never = new Promise<never>(() => {})
  const getFreeModels = vi.fn((off?: boolean, signal?: AbortSignal, cached?: boolean) => cached ? api.getFreeModels(off, signal) : never)
  const first = await open('/models', { getFreeModels })
  expect(first.page.findAll('.smart-tier-list .model-card')).toHaveLength(4)
  expect(getFreeModels.mock.calls.map((call) => call[2])).toEqual([true, undefined])
  first.page.unmount()

  const setItem = vi.spyOn(Storage.prototype, 'setItem').mockImplementationOnce(() => { throw new Error('full') })
  const { page: fresh } = await open('/models') // too big to save whole: the candidates are left out
  await vi.waitFor(() => expect(JSON.parse(localStorage.getItem('freerouter.models')!).candidates).toEqual([]))
  setItem.mockRestore()
  fresh.unmount()

  getFreeModels.mockClear()
  const later = await open('/models', { getFreeModels })
  expect(later.page.findAll('.smart-tier-list .model-card')).toHaveLength(4)
  expect(getFreeModels.mock.calls.map((call) => call[2])).toEqual([undefined])
  later.page.unmount()
})
