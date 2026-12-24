import { mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import shell from '../styles/shell.css?raw'
import { h, nextTick } from 'vue'
import MenuPopover from './MenuPopover.vue'
import { narrow } from './narrow'
import { positionMenu } from './useMenuPosition'
import { leaveTip, showTip } from './tip'

afterEach(() => { narrow.value = false; vi.useRealTimers(); vi.restoreAllMocks() })

test('on phones a press beside the sheet closes a menu, a press in it does not', async () => {
  const page = mount(MenuPopover, { attrs: { 'aria-label': 'Actions' }, slots: { default: () => h('span', { class: 'inside' }, 'Text') } })
  const menu = page.get<HTMLElement>('.menu')
  const inside = page.get('.inside')
  const hide = menu.element.hidePopover = vi.fn()
  menu.element.matches = () => true // jsdom has no popovers.
  await menu.trigger('click')
  expect(hide).not.toHaveBeenCalled()
  narrow.value = true
  await inside.trigger('click')
  expect(hide).not.toHaveBeenCalled()
  await menu.trigger('click')
  expect(hide).toHaveBeenCalledOnce()
})

test('only phones show the name of a menu in it', async () => {
  const page = mount(MenuPopover, { attrs: { 'aria-label': 'Actions' } })
  expect(page.find('.menu-title').exists()).toBe(false)
  narrow.value = true
  await nextTick()
  expect(page.get('.menu-title').text()).toBe('Actions')
})

test('a menu that opened on a wide screen drops its place on a phone', () => {
  const menu = document.createElement('div')
  positionMenu(menu, { point: { x: 40, y: 50 } })
  expect(menu.style.left).not.toBe('')
  narrow.value = true
  positionMenu(menu, { point: { x: 40, y: 50 } })
  expect([menu.style.left, menu.style.top, menu.style.width, menu.dataset.placed]).toEqual(['', '', '', ''])
})

test('a tip stays a moment after a finger lifts, and a newer tip is not cut off', () => {
  vi.useFakeTimers()
  HTMLElement.prototype.showPopover = vi.fn()
  const hide = HTMLElement.prototype.hidePopover = vi.fn()
  const leave = (pointerType: string) => leaveTip({ pointerType } as PointerEvent)
  showTip(document.body, 'One')
  hide.mockClear()
  leave('touch')
  expect(hide).not.toHaveBeenCalled()
  showTip(document.body, 'Two')
  hide.mockClear()
  vi.advanceTimersByTime(2000)
  expect(hide).not.toHaveBeenCalled()
  leave('mouse')
  expect(hide).toHaveBeenCalledOnce()
})

test('a long name cannot make the frame wider than the window', () => {
  expect(shell).toMatch(/^\.shell \{[^}]*grid-template-columns: minmax\(0, 1fr\)/m)
})
