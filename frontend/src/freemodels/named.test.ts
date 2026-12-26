import { flushPromises, mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import type { FreeModel } from '../api/api'
import NamedGroup from './NamedGroup.vue'

const choices = Array.from({ length: 30 }, (_, i) => ({ id: `m${i}`, label: `Model ${i}`, tier: null, pinned: false, available: true }) as unknown as FreeModel)

test('named models fill in batches, one page at a time', async () => {
  const group = mount(NamedGroup, { props: { title: 'Other', description: '', empty: '', choices, size: 20, loaded: true, loading: false, pinning: '', full: true } })
  const rows = () => group.findAll('tbody:not([aria-hidden]) tr')
  expect(rows()).toHaveLength(6)
  await vi.waitFor(async () => { await flushPromises(); expect(rows()).toHaveLength(20) })
  expect(group.get('button[aria-label="Pin: Model 0"]').attributes('disabled')).toBeDefined()
  const [previous, next] = group.findAll('.pager button')
  expect(previous.attributes('disabled')).toBeDefined()
  const table = group.get('.named-table').element
  table.scrollTop = 150
  await next.trigger('click')
  expect(table.scrollTop).toBe(0)
  await vi.waitFor(async () => { await flushPromises(); expect(rows()).toHaveLength(10) })
  expect(group.text()).toContain('21–30 of 30')
  await group.setProps({ choices: choices.slice(0, 10) })
  await vi.waitFor(async () => { await flushPromises(); expect(rows()).toHaveLength(10) })
  expect(rows()[0].text()).toContain('Model 0')
  expect(group.find('.pager').exists()).toBe(false)
  group.unmount()
})

test('named models distinguish available, limited, and unavailable without visible status labels', () => {
  const cooled = { router: 'omniroute', model_id: 'demo/model', cooled: true }
  const models = [
    { ...choices[0], smart_routes: [cooled] },
    { ...choices[1], available: false, smart_routes: [cooled] },
    { ...choices[2], available: false, routes: [{ ...cooled, status: 'In cooldown' }] },
    { ...choices[3], available: false },
  ]
  const group = mount(NamedGroup, { props: { title: 'Other', description: '', empty: '', choices: models, size: 20, loaded: true, loading: false, pinning: '', full: false } })
  const buttons = group.findAll('.row-open')
  expect(group.findAll('.brief-content').map((row) => row.attributes('data-availability'))).toEqual(['available', 'limited', 'limited', 'unavailable'])
  expect(buttons.map((button) => button.attributes('aria-label'))).toEqual(['Model 0: available', 'Model 1: limited', 'Model 2: limited', 'Model 3: unavailable'])
  expect(group.get('tbody').text()).not.toMatch(/available|ready|limited/i)
  group.unmount()
})

test('search and filters narrow the list, and closing the search shows every model again', async () => {
  const routed = choices.map((item, i) => ({ ...item, tier: i < 3 ? 'heavy' : null, routes: [{ router: i % 2 ? 'freeclaudecode' : 'omniroute', model_id: `vendor/route-${i}` }] }) as unknown as FreeModel)
  const group = mount(NamedGroup, { attachTo: document.body, props: { title: 'Other', description: '', empty: '', choices: routed, size: 20, loaded: true, loading: false, pinning: '', full: false } })
  const names = () => group.findAll('.row-open').map((item) => item.text())
  expect(group.get('th .sr-only').text()).toBe('Model')
  const first = group.get('tbody tr:first-child')
  expect(first.get('.brief-badge use').attributes('href')).toBe('#i-t-heavy')
  expect(first.get('.brief-copy .small').text()).toBe('Heavy · 1 catalog route')
  await group.get('.row-open').trigger('click')
  expect(group.emitted('open')).toEqual([[routed[0]]])
  await group.get('button[aria-label="Pin: Model 0"]').trigger('click')
  expect(group.emitted('pin')?.[0]?.[0]).toEqual(routed[0])
  expect(group.emitted('open')).toHaveLength(1)
  const option = (label: string) => group.findAll('.menu button').find((item) => item.text() === label)!
  const search = group.find('.group-head .icon-button')
  await group.findAll('.pager button')[1].trigger('click')
  await search.trigger('click')
  expect(document.activeElement).toBe(group.find('input').element)
  await option('Heavy').trigger('click')
  expect(names()).toEqual(['Model 0', 'Model 1', 'Model 2'])
  expect(group.find('.pager').exists()).toBe(false)
  await option('FreeClaudeCode').trigger('click')
  expect(names()).toEqual(['Model 1'])
  await group.find('input').setValue('VENDOR route-2')
  expect(group.text()).toContain('No model matches.')
  await search.trigger('click')
  expect(group.text()).toContain('1–20 of 30')
  group.unmount()
})
