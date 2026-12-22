import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { transportKey } from '../api/api'
import type { FreeModel } from '../api/api'
import NamedModels from './NamedModels.vue'

const model = { id: 'freemodels-a', label: 'A', tier: null, pinned: false, available: true } as unknown as FreeModel

test('dragging a model onto the pinned panel pins it at once and undoes a failed pin', async () => {
  let fail: (error: Error) => void = () => {}
  const put = vi.fn(() => new Promise((_, reject) => { fail = reject }))
  const page = mount(NamedModels, {
    props: { models: [model], loaded: true, loading: false },
    global: { provide: { [transportKey as symbol]: { putFreeModelsPinned: put } } },
  })
  const [pinned, other] = page.findAll('section')
  await vi.waitFor(async () => { await flushPromises(); expect(other.find('.freemodels-tile').exists()).toBe(true) })
  await other.find('.freemodels-tile').trigger('dragstart')
  expect(other.attributes('data-drop')).toBeUndefined()
  await pinned.trigger('drop')
  expect(put).toHaveBeenCalledWith('freemodels-a', true)
  expect(pinned.find('.freemodels-tile').exists()).toBe(true)
  fail(new Error('no'))
  await flushPromises()
  expect(pinned.find('.freemodels-tile').exists()).toBe(false)
  page.unmount()
})
