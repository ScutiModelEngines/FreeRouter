import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import { effectScope, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { transportKey } from '../api/api'
import { fakeTransport } from '../api/fake'
import { narrow } from '../ui/narrow'
import NotificationBell from './NotificationBell.vue'
import ProblemToasts from './ProblemToasts.vue'
import { useProblem } from './problems'

afterEach(() => { narrow.value = false; document.body.innerHTML = '' })

test('the bell counts new notifications, marks them read when opened and clears them', async () => {
  HTMLElement.prototype.showPopover = HTMLElement.prototype.hidePopover = () => {} // jsdom has none
  const fake = fakeTransport()
  const put = vi.fn(fake.putNotifications)
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:any(.*)*', component: { template: '<i />' } }] })
  const page = mount(NotificationBell, { attachTo: document.body, global: { plugins: [router], provide: { [transportKey as symbol]: { ...fake, putNotifications: put } } } })
  await flushPromises()
  const bell = page.get('.bell')
  expect(bell.attributes('aria-label')).toBe('Notifications, 5 new')
  expect(page.findAll('li a').map((link) => link.attributes('href'))).toEqual(['/connections', '/connections', '/benchmark', '/dashboard/omniroute', '/benchmark/history?run=bench_demo0', '/dashboard/freeclaudecode'])

  const newest = (await fake.getNotifications()).notifications[0].at
  const toggled = Object.assign(new Event('toggle'), { newState: 'open' })
  put.mockRejectedValueOnce(new Error('offline'))
  page.get('.notifications').element.dispatchEvent(toggled)
  await flushPromises()
  expect(bell.attributes('aria-label')).toBe('Notifications, 5 new') // not saved, so still new
  page.get('.notifications').element.dispatchEvent(Object.assign(new Event('toggle'), { newState: 'closed' }))
  await flushPromises()
  page.get('.notifications').element.dispatchEvent(Object.assign(new Event('toggle'), { newState: 'open' }))
  await flushPromises()
  expect(put).toHaveBeenLastCalledWith(newest, false)
  expect(bell.attributes('aria-label')).toBe('Notifications')

  await page.get('[aria-label="Clear all"]').trigger('click')
  await vi.waitFor(() => expect(page.text()).toContain('No notifications.'))
  expect(put).toHaveBeenLastCalledWith(newest, true)
  page.unmount()
})

test('the same error shows once, stays under the bell after closing, and leaves when a retry works', async () => {
  narrow.value = true
  HTMLDialogElement.prototype.showModal = function () { this.open = true }
  HTMLDialogElement.prototype.close = function () { this.open = false; this.dispatchEvent(new Event('close')) }
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:any(.*)*', component: { template: '<i />' } }] })
  const provide = { [transportKey as symbol]: { ...fakeTransport(), getNotifications: async () => ({ notifications: [] }) } }
  const bell = mount(NotificationBell, { attachTo: document.body, global: { plugins: [router], provide } })
  const toasts = mount(ProblemToasts, { attachTo: document.body })
  const [one, two] = [ref('Offline.'), ref('Offline.')]
  const scope = effectScope()
  scope.run(() => [one, two].forEach((error) => useProblem(error, async () => { error.value = ''; return true })))
  await flushPromises()
  expect(toasts.findAll('.toast')).toHaveLength(1)
  await toasts.get('[aria-label="Close message"]').trigger('click')
  expect(toasts.findAll('.toast')).toHaveLength(0)

  await bell.get('.bell').trigger('click')
  const sheet = bell.get('dialog[open]')
  expect(sheet.text()).toContain('Offline.')
  await sheet.get('li button').trigger('click')
  await flushPromises()
  expect([one.value, two.value]).toEqual(['', ''])
  expect(sheet.text()).toContain('No notifications.')
  one.value = 'Offline.'
  await flushPromises()
  expect(toasts.findAll('.toast')).toHaveLength(1)
  scope.stop()
  await flushPromises()
  expect(toasts.findAll('.toast')).toHaveLength(0)
  bell.unmount()
  toasts.unmount()
})
