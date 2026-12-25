import { flushPromises } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { keyState, when } from '../dashboard/util'
import { open } from './testing'

test('the connect panel gives the address and header of the chosen API', async () => {
  const { page } = await open('/keys')
  const values = () => page.findAll('.connect code').map((code) => code.text())
  expect(values()[1]).toBe('x-api-key')
  const anthropic = values()[0]
  await page.findAll('.connect [role=tab]')[1].trigger('click')
  expect(values()).toEqual([`${anthropic}/v1`, 'Authorization: Bearer'])
  await page.find('button[aria-label="Setup examples"]').trigger('click')
  const examples = () => page.findAll('dialog[open] pre').map((block) => JSON.parse(block.text()))
  expect(examples().map((example) => example.provider.freerouter.options.baseURL)).toEqual([`${anthropic}/v1`, `${anthropic}/v1`])
  await page.findAll('.connect [role=tab]')[0].trigger('click')
  expect(examples().map((example) => example.env.ANTHROPIC_BASE_URL)).toEqual([anthropic])
})

test('a new key shows once, cannot be dismissed by accident, and is gone after Done', async () => {
  const { page } = await open('/keys', {
    createClient: async ({ name }) => ({ id: 'x', name, created: 1, last_used: null, token: 'fr_mock' }),
  })
  await page.findAll('button').find((button) => button.text().startsWith('New key'))!.trigger('click')
  await page.find('dialog[open] input').setValue('bridge')
  await page.find('dialog[open] form').trigger('submit')
  await flushPromises()
  const dialog = page.find('dialog[open]')
  expect((dialog.find('input').element as HTMLInputElement).value).toBe('fr_mock')
  await dialog.trigger('cancel')
  expect((dialog.element as HTMLDialogElement).open).toBe(true)
  await dialog.find('button.primary').trigger('click')
  await flushPromises()
  expect((dialog.element as HTMLDialogElement).open).toBe(false)
  expect(page.html()).not.toContain('fr_mock')
})

test('editing a key sends its expiry only when it changed, and rotating shows the new key once', async () => {
  const { page, api } = await open('/keys')
  const update = vi.spyOn(api, 'updateClient')
  const fields = () => page.findAll('dialog[open] input')
  await page.find('button[aria-label="Edit: Demo script"]').trigger('click')
  await flushPromises()
  expect(fields().map((field) => (field.element as HTMLInputElement).value)).toEqual(['Demo script', '30', '29'])
  await fields()[0].setValue('Laptop')
  await fields()[1].setValue('')
  await page.find('dialog[open] form').trigger('submit')
  await flushPromises()
  expect(update).toHaveBeenLastCalledWith('demo0002', { name: 'Laptop', rate: null })
  expect(page.find('dialog[open]').exists()).toBe(false)
  expect(page.text()).toContain('Laptop')

  await page.find('button[aria-label="Rotate: Laptop"]').trigger('click')
  await page.find('dialog[open] button.error').trigger('click')
  await flushPromises()
  expect(page.findAll('dialog[open]')).toHaveLength(1)
  expect((fields()[0].element as HTMLInputElement).value).toContain('ROTATED')
  await page.find('dialog[open] button.primary').trigger('click')
  expect(page.html()).not.toContain('ROTATED')
})

test('a key card says when its key expires', () => {
  const now = 1_000_000_000
  const state = (last_used: number | null, expires?: number) => keyState({ id: 'x', name: 'x', created: 0, last_used, expires }, now).text
  expect([state(1), state(null), state(1, now + 30 * 86400), state(1, now + 86400), state(1, now)])
    .toEqual(['Active', 'Not used yet', 'Active', 'Expires soon', 'Expired'])
})
