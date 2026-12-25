import { mount } from '@vue/test-utils'
import { afterEach, beforeAll, expect, test, vi } from 'vitest'
import AppDialog from './AppDialog.vue'
import { narrow } from './narrow'
import { trackSheetDrag } from './sheet-drag'

HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', '') }
beforeAll(trackSheetDrag)
afterEach(() => { narrow.value = false; vi.restoreAllMocks(); document.body.replaceChildren() })

function open(dismissible = true) {
  const page = mount(AppDialog, { attachTo: document.body, props: { open: true, title: 'Test', dismissible } })
  const sheet = page.get('dialog').element as HTMLDialogElement
  vi.spyOn(sheet, 'offsetHeight', 'get').mockReturnValue(600)
  const shut = vi.spyOn(sheet, 'close').mockImplementation(() => sheet.removeAttribute('open'))
  const pull = (way: number) => {
    const at = (type: string, clientY: number, timeStamp: number) => {
      const event = new MouseEvent(type, { bubbles: true, clientY })
      Object.defineProperty(event, 'timeStamp', { value: timeStamp })
      page.get('h2').element.dispatchEvent(event)
    }
    at('pointerdown', 100, 0)
    at('pointermove', 100 + way, 1000)
    const moved = sheet.style.transform
    at('pointerup', 100 + way, 1500)
    return moved
  }
  return { page, shut, pull }
}

test('a long pull on the top of a phone sheet closes it, a short one does not', () => {
  narrow.value = true
  const { page, shut, pull } = open()
  expect(pull(60)).toBe('translateY(60px)')
  expect(shut).not.toHaveBeenCalled()
  pull(200)
  expect(shut).toHaveBeenCalledOnce()
  page.unmount()
})

test('a dialog that must stay open, or one on a wide screen, does not close', () => {
  narrow.value = true
  const busy = open(false)
  busy.pull(200)
  expect(busy.shut).not.toHaveBeenCalled()
  busy.page.unmount()
  narrow.value = false
  const wide = open()
  expect(wide.pull(200)).toBe('')
  expect(wide.shut).not.toHaveBeenCalled()
  wide.page.unmount()
})
