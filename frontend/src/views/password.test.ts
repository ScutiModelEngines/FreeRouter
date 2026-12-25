import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { transportKey } from '../api/api'
import { fakeTransport } from '../api/fake'
import SetupView from './SetupView.vue'

async function open() {
  const setup = vi.fn(async () => {})
  const api = { ...fakeTransport(), getAuth: async () => ({ setup: true, signed_in: false }), setup }
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:rest(.*)*', component: SetupView }] })
  const page = mount(SetupView, { attachTo: document.body, global: { plugins: [router], provide: { [transportKey as symbol]: api } } })
  await flushPromises()
  await page.get('input[autocomplete="one-time-code"]').setValue('mock-code')
  await page.get('input[type="password"]').setValue('mock-password')
  return { page, setup }
}

test('the button shows the password without submitting, and hides it again', async () => {
  const { page, setup } = await open()
  await page.get('button[aria-label="Show password"]').trigger('click')
  expect(page.findAll('input[type="password"]')).toHaveLength(0)
  expect(page.findAll('.password-field')).toHaveLength(1)
  await page.get('button[aria-label="Hide password"]').trigger('click')
  expect(page.findAll('input[type="password"]')).toHaveLength(2)
  expect((page.get('input[type="password"]').element as HTMLInputElement).value).toBe('mock-password')
  expect(setup).not.toHaveBeenCalled()
})

test('a hidden password must be repeated, a visible one not', async () => {
  const { page, setup } = await open()
  await page.get('form').trigger('submit')
  expect(setup).not.toHaveBeenCalled()
  await page.get('button[aria-label="Show password"]').trigger('click')
  await page.get('form').trigger('submit')
  expect(setup).toHaveBeenCalledWith('mock-code', 'mock-password')
})
