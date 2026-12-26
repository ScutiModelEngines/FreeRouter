import { beforeEach, expect, test } from 'vitest'
import { nextTick, shallowRef } from 'vue'
import { remembered } from './remembered'

beforeEach(() => localStorage.clear())

test('gives the last value, and the first one when there is none or it is damaged', async () => {
  const rows = shallowRef<number>()
  expect(remembered('rows', 5, () => rows.value)).toBe(5)
  rows.value = 0
  await nextTick()
  expect(remembered('rows', 5, () => undefined)).toBe(0)
  localStorage.setItem('freerouter.shape.rows', '{')
  expect(remembered('rows', 5, () => undefined)).toBe(5)
})
