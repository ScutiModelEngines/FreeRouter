import { expect, test, vi } from 'vitest'
import type { SessionRow } from '../api/api'
import { byDay } from '../sessions/format'
import { open } from './testing'

test('a session opens beside the list, and a label on its turn shows in the list', async () => {
  const { page } = await open('/sessions')
  const row = page.find('.list li a')
  await row.trigger('click')
  await vi.waitFor(() => expect(page.findAll('.turn')).toHaveLength(2))
  expect(page.find('.list li a').attributes('aria-current')).toBe('page')
  expect(page.find('.note input').attributes('disabled')).toBeDefined()
  await page.find('.labels button').trigger('click')
  await vi.waitFor(() => expect(page.find('.list li a').text()).toContain('Good 1'))
  expect(page.find('.note input').attributes('disabled')).toBeUndefined()

  await page.get('[aria-label="Hide the session list"]').trigger('click')
  expect(page.get('.sessions-page').classes()).toContain('focused')
  page.unmount()

  const { page: again } = await open('/sessions')
  expect(again.get('.sessions-page').classes()).toContain('focused')
  await again.get('[aria-label="Show the session list"]').trigger('click')
  expect(again.get('.sessions-page').classes()).not.toContain('focused')
  again.unmount()
})

test('sessions are grouped by day', () => {
  const at = (day: number, hour: number) => ({ last_at: new Date(2026, 5, day, hour).getTime() / 1000 }) as SessionRow
  const days = byDay([at(10, 9), at(10, 1), at(9, 23), at(2, 5)], new Date(2026, 5, 10, 12))
  expect(days.map((day) => day.rows.length)).toEqual([2, 1, 1])
  expect(days.slice(0, 2).map((day) => day.title)).toEqual(['Today', 'Yesterday'])
})
