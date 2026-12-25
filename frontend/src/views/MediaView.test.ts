import { flushPromises } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { open } from './testing'

test('media: cards stand in groups, and one that needs a model asks for it at once', async () => {
  const { page, router } = await open('/media')
  const group = (name: string) => page.findAll(`.media-group[aria-label="${name}"] .media-card`)
  await vi.waitFor(() => expect(page.findAll('.media-group h3').map((title) => title.text())).toEqual(['Needs setup', 'Available', 'Unavailable']))
  expect(['Needs setup', 'Available', 'Unavailable'].map((name) => group(name).length)).toEqual([2, 6, 1])
  await group('Needs setup')[0].trigger('click')
  await vi.waitFor(() => expect(page.findAll('.option')).toHaveLength(3)) // no Automatic: vectors do not mix
  await page.findAll('.option')[0].trigger('click')
  await vi.waitFor(() => expect(group('Available')).toHaveLength(7))
  expect(group('Available')[0].text()).toContain('bge-m3')
  await group('Unavailable')[0].trigger('click')
  await page.findAll('.dialog-actions button').find((button) => button.text() === 'Test')!.trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/playground/video')
  page.unmount()
})
