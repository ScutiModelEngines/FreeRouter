import { flushPromises } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { fakeTransport } from '../api/fake'
import { open, refuse } from './testing'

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

  const save = Storage.prototype.setItem
  let full = true
  const setItem = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(function (this: Storage, key, value) {
    if (key !== 'freerouter.models' || !full) return save.call(this, key, value)
    full = false
    throw new Error('full')
  })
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

test('a route or a whole model moves to another named model, and back', async () => {
  const api = fakeTransport()
  const moveFreeModels = vi.fn(api.moveFreeModels)
  const { page } = await open('/models', { getFreeModels: api.getFreeModels, moveFreeModels })
  const settle = async () => { for (let i = 0; i < 4; i++) await flushPromises() }
  const press = async (label: string) => { await page.get(`button[aria-label="${label}"]`).trigger('click'); await settle() }
  const row = (name: string) => page.findAll('.row-open').find((item) => item.text() === name)
  const [routing, picker] = [() => page.get('.freemodels-routing-dialog'), () => page.findAll('dialog').find((item) => item.text().includes('will answer for the model'))!]
  const pick = async (name: string) => { await picker().findAll('.option').find((item) => item.text().includes(name))!.trigger('click'); await settle() }

  await row('Demo Alpha')!.trigger('click')
  await press('Move to another model: demo/alpha-70b')
  expect(picker().element.open).toBe(true)
  expect(picker().findAll('.option')).toHaveLength(1) // not the model it is in
  await pick('Demo Beta')
  expect(moveFreeModels).toHaveBeenLastCalledWith({ router: 'freellmapi', model_id: 'demo/alpha-70b' }, 'freemodels-demo-beta')
  expect(picker().element.open).toBe(false)
  expect(routing().text()).toContain('Not listed in available catalogs.')

  await row('Demo Beta')!.trigger('click')
  expect(routing().text()).toContain('Moved here')
  await press('Undo the move: demo/alpha-70b')
  expect(moveFreeModels).toHaveBeenLastCalledWith({ router: 'freellmapi', model_id: 'demo/alpha-70b' }, null)
  expect(routing().text()).not.toContain('Moved here')

  await press('Move all routes of Demo Beta')
  await pick('Demo Alpha')
  expect(moveFreeModels).toHaveBeenLastCalledWith({ id: 'freemodels-demo-beta' }, 'freemodels-demo-alpha')
  expect(routing().element).toHaveProperty('open', false) // the model is gone
  await row('Demo Alpha')!.trigger('click')
  await press('Undo the merge: Demo Beta')
  expect(row('Demo Beta')).toBeDefined()
})

test('a refused move keeps the picker open with the reason', async () => {
  const { page } = await open('/models', { moveFreeModels: refuse(400, 'Choose a different model.') })
  await page.findAll('.row-open').find((item) => item.text() === 'Demo Alpha')!.trigger('click')
  await page.get('button[aria-label="Move to another model: demo/alpha-70b"]').trigger('click')
  await page.get('.picker .option').trigger('click')
  await flushPromises()
  expect(page.get('.picker').text()).toContain('Choose a different model.')
})

test('the tier of a named model is set by hand, and a refused change goes back', async () => {
  const api = fakeTransport()
  const putFreeModelsTier = vi.fn(api.putFreeModelsTier)
  const { page } = await open('/models', { getFreeModels: api.getFreeModels, putFreeModelsTier })
  const settle = async () => { for (let i = 0; i < 4; i++) await flushPromises() }
  await page.findAll('.row-open').find((item) => item.text() === 'Demo Alpha')!.trigger('click')
  const field = () => page.get('.tier-field')
  const pick = async (label: string) => { await field().findAll('.menu button').find((item) => item.text() === label)!.trigger('click'); await settle() }

  expect(field().find('[aria-label="Tier: Automatic"]').exists()).toBe(true)
  await pick('Extreme')
  expect(putFreeModelsTier).toHaveBeenLastCalledWith('freemodels-demo-alpha', 'extreme')
  expect(field().find('[aria-label="Tier: Extreme"]').exists()).toBe(true)

  putFreeModelsTier.mockRejectedValueOnce(new Error('No connection.'))
  await pick('Light')
  expect(field().get('[role=alert]').text()).not.toBe('')
  expect(field().find('[aria-label="Tier: Extreme"]').exists()).toBe(true)

  await pick('Automatic')
  expect(putFreeModelsTier).toHaveBeenLastCalledWith('freemodels-demo-alpha', null)
  expect(field().find('[aria-label="Tier: Automatic"]').exists()).toBe(true)
})

test('the test button of a route runs a benchmark of that route and says what came out', async () => {
  const api = fakeTransport()
  const previewFreeModelsBenchmark = vi.fn(api.previewFreeModelsBenchmark)
  const { startFreeModelsBenchmark, getFreeModels } = api
  const getFreeModelsBenchmark = vi.fn(api.getFreeModelsBenchmark)
  const { page } = await open('/models', { getFreeModels, previewFreeModelsBenchmark, startFreeModelsBenchmark, getFreeModelsBenchmark })
  await page.findAll('.row-open').find((item) => item.text() === 'Demo Alpha')!.trigger('click')
  const button = page.get('button[aria-label="Test this route: demo/alpha-70b"]')
  await button.trigger('click')
  expect(page.get('.route-test').text()).toBe('Testing…')
  await vi.waitFor(() => expect(page.get('.route-test').text()).toBe('Test passed in 1.3 s.'))
  const route = { router: 'freellmapi', model_id: 'demo/alpha-70b', upstream_id: 'demo' }
  expect(previewFreeModelsBenchmark).toHaveBeenCalledExactlyOnceWith([route], null, 60, { include_assumed: false })
})

test('a route that may not be tested says why', async () => {
  const api = fakeTransport()
  const excluded = [{ router: 'freellmapi', model_id: 'demo/alpha-70b', upstream_id: 'demo', reason: 'Route is paid.' }]
  const { page } = await open('/models', {
    previewFreeModelsBenchmark: async (...args) => ({ ...await api.previewFreeModelsBenchmark(...args), eligible: [], excluded }),
  })
  await page.findAll('.row-open').find((item) => item.text() === 'Demo Alpha')!.trigger('click')
  await page.get('button[aria-label="Test this route: demo/alpha-70b"]').trigger('click')
  await vi.waitFor(() => expect(page.get('.route-test').text()).toBe('Not tested: Route is paid.'))
})

test('a route with an unknown price is tested as free only after a tier and the word of the user', async () => {
  const api = fakeTransport()
  const previewFreeModelsBenchmark = vi.fn(api.previewFreeModelsBenchmark)
  const withdrawFreeModelsRoute = vi.fn(api.withdrawFreeModelsRoute)
  const { getFreeModels, putFreeModelsTier, startFreeModelsBenchmark, getFreeModelsBenchmark } = api
  const { page } = await open('/models', { getFreeModels, putFreeModelsTier, previewFreeModelsBenchmark, startFreeModelsBenchmark, getFreeModelsBenchmark, withdrawFreeModelsRoute })
  await page.findAll('.row-open').find((item) => item.text() === 'Demo Beta')!.trigger('click')
  const button = () => page.get<HTMLButtonElement>('.route-free button')
  expect(button().element.disabled).toBe(true)
  await page.get('.tier-field').findAll('.menu button').find((item) => item.text() === 'Heavy')!.trigger('click')
  await vi.waitFor(() => expect(button().element.disabled).toBe(false))
  await button().trigger('click')
  await vi.waitFor(() => expect(page.get('.route-test').text()).toBe('Test passed in 1.3 s.'))
  const route = { router: 'omniroute', model_id: 'demo/beta-mini', upstream_id: 'demo' }
  expect(previewFreeModelsBenchmark).toHaveBeenCalledExactlyOnceWith([route], null, 60, { include_assumed: true, allow_assumed_smart: true })

  await vi.waitFor(() => expect(button().text()).toBe('Stop using as free'))
  await button().trigger('click')
  await vi.waitFor(() => expect(button().text()).toBe('Test as free'))
  expect(withdrawFreeModelsRoute).toHaveBeenCalledExactlyOnceWith(route)
})
