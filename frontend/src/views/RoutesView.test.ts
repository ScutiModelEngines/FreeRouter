import { flushPromises } from '@vue/test-utils'
import { expect, test } from 'vitest'
import { fakeTransport } from '../api/fake'
import { open } from './testing'

test('the routes page switches lists with its tabs', async () => {
  const overview = await fakeTransport().getOverview()
  const { page, router } = await open('/routes')
  expect(page.findAll('.route-list li')).toHaveLength(50)
  await page.get('.route-list .row-open').trigger('click')
  expect(page.get('dialog').text()).toContain('First token')
  await router.push(page.findAll('.routes-page .steps a')[1].attributes('href')!)
  await flushPromises()
  expect(page.find('.routes-page .steps [aria-current]').text()).toBe('Active cooldowns')
  expect(page.findAll('.route-list li')).toHaveLength(overview.cooldowns.length)
})

test('the routes page shows 50 routes at a time and starts each list at its first page', async () => {
  const overview = await fakeTransport().getOverview()
  const many = (length: number) => Array.from({ length }, (_, n) => ({ ...overview.cooldowns[0], model: `demo/${n + 1}` }))
  let cooldowns = many(120)
  const { page, router } = await open('/routes/cooldowns', { getOverview: async () => ({ ...overview, recent_routes: [], cooldowns }) })
  const next = () => page.findAll('.pager button')[1]
  expect(page.findAll('.route-list li')).toHaveLength(50)
  await next().trigger('click')
  await next().trigger('click')
  expect(page.findAll('.route-list li')).toHaveLength(20)
  expect(page.find('.pager').text()).toContain('101–120 of 120')
  expect(next().attributes('disabled')).toBeDefined()
  cooldowns = many(60)
  document.dispatchEvent(new Event('visibilitychange'))
  await flushPromises()
  expect(page.find('.pager').text()).toContain('51–60 of 60')
  await router.push('/routes')
  await flushPromises()
  expect(page.find('.pager').exists()).toBe(false)
  await router.push('/routes/cooldowns')
  await flushPromises()
  expect(page.find('.pager').text()).toContain('1–50 of 60')
})
