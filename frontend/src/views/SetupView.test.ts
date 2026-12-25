import { flushPromises } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { open, signedOut } from './testing'

test('setup is only for the first run and needs matching passwords', async () => {
  const done = await open('/setup', signedOut)
  await flushPromises()
  expect(done.router.currentRoute.value.path).toBe('/login')
  done.page.unmount()

  const setup = vi.fn(async () => {})
  const { page, router } = await open('/setup', { getAuth: async () => ({ setup: true, signed_in: false }), setup })
  const [code, password, repeat] = page.findAll('input')
  await code.setValue(' abc ')
  await password.setValue('a long password')
  await repeat.setValue('another')
  await page.find('form').trigger('submit')
  expect(setup).not.toHaveBeenCalled()
  await repeat.setValue('a long password')
  await page.find('form').trigger('submit')
  await flushPromises()
  expect(setup).toHaveBeenCalledWith('abc', 'a long password')
  expect(router.currentRoute.value.path).toBe('/dashboard')
})
