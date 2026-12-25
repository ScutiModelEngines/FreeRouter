import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { transportKey } from '../api/api'
import { fakeTransport } from '../api/fake'
import NotificationBell from './NotificationBell.vue'

test('the bell counts new notifications, marks them read when opened and clears them', async () => {
  HTMLElement.prototype.showPopover = HTMLElement.prototype.hidePopover = () => {} // jsdom has none
  const fake = fakeTransport()
  const put = vi.fn(fake.putNotifications)
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:any(.*)*', component: { template: '<i />' } }] })
  const page = mount(NotificationBell, { attachTo: document.body, global: { plugins: [router], provide: { [transportKey as symbol]: { ...fake, putNotifications: put } } } })
  await flushPromises()
  const bell = page.get('.bell')
  expect(bell.attributes('aria-label')).toBe('Notifications, 2 new')
  expect(page.findAll('li a').map((link) => link.attributes('href'))).toEqual(['/dashboard/omniroute', '/benchmark/history?run=bench_demo0', '/dashboard/openllm'])

  const newest = (await fake.getNotifications()).notifications[0].at
  const toggled = Object.assign(new Event('toggle'), { newState: 'open' })
  put.mockRejectedValueOnce(new Error('offline'))
  page.get('.notifications').element.dispatchEvent(toggled)
  await flushPromises()
  expect(bell.attributes('aria-label')).toBe('Notifications, 2 new') // not saved, so still new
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
