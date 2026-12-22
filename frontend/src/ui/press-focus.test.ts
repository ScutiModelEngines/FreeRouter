import { expect, test } from 'vitest'
import { trackPressFocus } from './press-focus'

test('a press hides focus outlines until the keyboard moves the focus', () => {
  document.body.innerHTML = '<button></button><input>'
  const [button, input] = [...document.body.children]
  const hidden = () => 'press' in document.documentElement.dataset
  const press = () => button.dispatchEvent(new Event('pointerdown', { bubbles: true }))
  const key = (target: Element, name: string) => target.dispatchEvent(new KeyboardEvent('keydown', { key: name, bubbles: true }))
  trackPressFocus()
  expect(hidden()).toBe(false)
  press()
  key(button, 'Escape')
  key(input, 'a')
  key(input, 'ArrowLeft')
  expect(hidden()).toBe(true)
  key(input, 'Tab')
  expect(hidden()).toBe(false)
  press()
  key(button, 'ArrowDown')
  expect(hidden()).toBe(false)
})
