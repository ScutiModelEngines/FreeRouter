import { flushPromises } from '@vue/test-utils'
import { expect, test } from 'vitest'
import { open, refuse, signedOut } from './testing'

test('sign-in follows only its own paths and shows a wrong password at the field', async () => {
  const targets = { '/models': '/models', '//evil.invalid': '/dashboard', 'https://evil.invalid': '/dashboard', '/\\evil.invalid': '/dashboard' }
  for (const [next, target] of Object.entries(targets)) {
    const { page, router } = await open('/login?next=' + encodeURIComponent(next), { ...signedOut, login: async () => {} })
    await page.find('input').setValue('some password')
    await page.find('form').trigger('submit')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe(target)
    page.unmount()
  }
  const { page } = await open('/login', { ...signedOut, login: refuse(401, 'Wrong password.') })
  await page.find('input').setValue('some password')
  await page.find('form').trigger('submit')
  await flushPromises()
  expect(page.find('#' + page.find('input').attributes('aria-describedby')).text()).toBe('Wrong password.')
})
