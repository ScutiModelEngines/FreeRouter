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

test('search and filters narrow the list, and closing the search shows every model again', async () => {
  const routed = choices.map((item, i) => ({ ...item, tier: i < 3 ? 'heavy' : null, routes: [{ router: i % 2 ? 'openllm' : 'omniroute', model_id: `vendor/route-${i}` }] }) as unknown as FreeModel)
  const group = mount(NamedGroup, { attachTo: document.body, props: { title: 'Other', description: '', empty: '', choices: routed, size: 20, loaded: true, loading: false, pinning: '', full: false } })
  const names = () => group.findAll('.freemodels-tier-name').map((item) => item.text())
  const option = (label: string) => group.findAll('.menu button').find((item) => item.text() === label)!
  const search = group.find('.group-head .icon-button')
  await group.findAll('.pager button')[1].trigger('click')
  await search.trigger('click')
  expect(document.activeElement).toBe(group.find('input').element)
  await option('Heavy').trigger('click')
  expect(names()).toEqual(['Model 0', 'Model 1', 'Model 2'])
  expect(group.text()).toContain('Page 1 of 1 · 3 of 30 models')
  await option('OpenLLM').trigger('click')
  expect(names()).toEqual(['Model 1'])
  await group.find('input').setValue('VENDOR route-2')
  expect(group.text()).toContain('No model matches.')
  await search.trigger('click')
  expect(group.text()).toContain('Page 1 of 2 · 30 models')
  group.unmount()
})
