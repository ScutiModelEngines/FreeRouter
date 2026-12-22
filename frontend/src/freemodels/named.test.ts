import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import type { FreeModel } from '../api/api'
import NamedGroup from './NamedGroup.vue'

const choices = Array.from({ length: 30 }, (_, i) => ({ id: `m${i}`, label: `Model ${i}`, tier: null, pinned: false, available: true }) as unknown as FreeModel)

test('named models fill in batches, one page at a time', async () => {
  const group = mount(NamedGroup, { props: { title: 'Other', description: '', empty: '', choices, size: 20, loaded: true, loading: false, pinning: '', full: true } })
  const tiles = () => group.findAll('.freemodels-tile').length
  expect(tiles()).toBe(6)
  await vi.waitFor(async () => { await flushPromises(); expect(tiles()).toBe(20) })
  expect(group.find('.freemodels-pin').attributes('disabled')).toBeDefined()
  const [previous, next] = group.findAll('.pager button')
  expect(previous.attributes('disabled')).toBeDefined()
  await next.trigger('click')
  await vi.waitFor(async () => { await flushPromises(); expect(tiles()).toBe(10) })
  expect(group.text()).toContain('Page 2 of 2')
  await group.setProps({ choices: choices.slice(0, 10) })
  await vi.waitFor(async () => { await flushPromises(); expect(tiles() + group.findAll('.blank').length).toBe(20) })
  group.unmount()
})
