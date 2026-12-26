import { flushPromises } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { fakeTransport } from '../api/fake'
import { open } from './testing'

test('connections: test all skips a provider without a key, and each key is added as its own account', async () => {
  const testConnection = vi.fn(async (id: string) => ({ ok: id !== 'omniroute', message: id === 'omniroute' ? 'refused' : 'Connected.' }))
  const saveConnection = vi.fn(async () => {})
  const addAccount = vi.fn(async () => {})
  const removeAccount = vi.fn(async () => {})
  const rows = await fakeTransport().listConnections()
  Object.assign(rows.find((row) => row.id === 'freeclaudecode')!, { has_key: false, accounts: [] })
  const { page } = await open('/connections', { testConnection, saveConnection, addAccount, removeAccount, listConnections: async () => rows })
  const card = (name: string) => page.findAll('.link-card').find((item) => item.find('h3').text() === name)!
  expect(card('FreeClaudeCode').text()).toContain('Needs a key')
  expect(card('OmniRoute').text()).toContain('Down')
  expect(card('OmniRoute').text()).toContain('Internal addresshttp://omniroute:20128Server port29651')
  await page.findAll('button').find((button) => button.text() === 'Test all')!.trigger('click')
  await flushPromises()
  expect(testConnection.mock.calls.map(([id]) => id)).toEqual(['freellmapi', 'omniroute'])
  expect(card('OmniRoute').text()).toContain('Test failed')
  expect(card('OmniRoute').text()).toContain('refused')
  expect(card('FreeLLMAPI').text()).toContain('Connected')

  await page.find('[aria-label="Edit OmniRoute"]').trigger('click')
  const form = page.findAll('dialog form').find((item) => item.text().includes('OmniRoute connection'))!
  await form.trigger('submit')
  await flushPromises()
  expect(saveConnection).toHaveBeenLastCalledWith('omniroute', { url: 'http://omniroute:20128' })
  expect(card('OmniRoute').text()).not.toContain('refused')
  await page.find('[aria-label="Edit OmniRoute"]').trigger('click')
  // Save shows its result for a second.
  await vi.waitFor(() => expect(form.find('[data-pressing]').exists()).toBe(false), 3000)
  await form.find('input[autocomplete="new-password"]').setValue(' new ')
  await form.trigger('submit')
  await flushPromises()
  expect(addAccount).toHaveBeenLastCalledWith('omniroute', { key: 'new' })
  await vi.waitFor(() => expect(form.find('[data-pressing]').exists()).toBe(false), 3000)

  expect(card('FreeLLMAPI').text()).toContain('Keys3 accounts')
  await page.find('[aria-label="Edit FreeLLMAPI"]').trigger('click')
  const dialog = page.findAll('dialog form').find((item) => item.text().includes('FreeLLMAPI connection'))!
  expect(dialog.text()).toContain('WorkAt its limit')
  await dialog.find('input[maxlength="40"]').setValue('Fourth')
  await dialog.find('input[autocomplete="new-password"]').setValue('k4')
  await dialog.find('[aria-label="Add account"]').trigger('click')
  await flushPromises()
  expect(addAccount).toHaveBeenLastCalledWith('freellmapi', { key: 'k4', name: 'Fourth' })
  await dialog.find('[aria-label="Remove Work"]').trigger('click')
  await page.findAll('button').find((button) => button.text() === 'Remove account')!.trigger('click')
  await flushPromises()
  expect(removeAccount).toHaveBeenLastCalledWith('freellmapi', 'a1')
})

test('connections: a new version can be installed, and automatic updates turn off', async () => {
  const updates = await fakeTransport().getUpdates()
  const installUpdate = vi.fn(async () => { updates.providers[0].state = 'waiting'; return updates })
  const setAutoUpdate = vi.fn(async (_id: string, auto: boolean) => { updates.providers[1].auto = auto; return updates })
  const { page } = await open('/connections', { getUpdates: async () => structuredClone(updates), installUpdate, setAutoUpdate })
  const card = (name: string) => page.findAll('.link-card').find((item) => item.find('h3').text() === name)!
  expect(card('FreeLLMAPI').text()).toContain('Version 0.16.790.16.86 is available')
  expect(card('OmniRoute').text()).toContain('3.8.56: Did not start')
  expect(card('FreeClaudeCode').text()).toContain('Up to date')
  expect(card('FreeClaudeCode').find('[title="Update now"]').exists()).toBe(false)
  await card('FreeLLMAPI').find('[title="Update now"]').trigger('click')
  await flushPromises()
  expect(installUpdate).toHaveBeenCalledWith('freellmapi')
  expect(card('FreeLLMAPI').text()).toContain('Waiting for the update')
  await card('OmniRoute').find('[role="switch"]').setValue(false)
  await flushPromises()
  expect(setAutoUpdate).toHaveBeenCalledWith('omniroute', false)
})
