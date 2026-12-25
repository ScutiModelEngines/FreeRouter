import { expect, test, vi } from 'vitest'
import { axis, change, duration, points } from '../analysis/format'
import { LISTS } from '../analysis/list-info'
import { fakeTransport } from '../api/fake'
import { open } from './testing'

test('the analysis page draws every view, switches a chart to its table and asks for the chosen time', async () => {
  const views: Record<string, string> = {
    '/analysis': 'Busiest hours', '/analysis/speed': 'Fastest models', '/analysis/reliability': 'Failover',
    '/analysis/tokens': 'Tokens by model', '/analysis/benchmarks': 'Pass rate',
  }
  for (const [path, text] of Object.entries(views)) {
    const { page, errors } = await open(path)
    expect(page.text(), path).toContain(text)
    expect(page.html(), path).not.toMatch(/NaN|undefined|Infinity/)
    expect(errors, path).toEqual([])
    page.unmount()
  }
  const asked = vi.fn(fakeTransport().getAnalysis)
  const { page } = await open('/analysis', { getAnalysis: asked })
  expect(page.text()).toContain('Demo laptop')
  expect(page.text()).toContain('Deleted key (demo-gone)')
  expect(page.find('.stat-tiles').text()).toMatch(/12% ↑.*per day · busiest day \w+ \d+.*answered · [\d,]+ failed/)
  expect(page.find('.chart-peak').exists()).toBe(true)
  await page.findAll('.stats [role=tab]')[1].trigger('click')
  expect(page.find('.stat-tiles').text()).toContain('Failed requests')
  await page.find('[aria-label="Show table: General stats"]').trigger('click')
  expect(page.findAll('.chart-table tbody tr')).toHaveLength(29)
  await page.findAll('.select-menu button').find((button) => button.text() === 'Last 24 hours')!.trigger('click')
  await vi.waitFor(() => expect(page.findAll('.chart-table tbody tr')).toHaveLength(25))
  expect(asked.mock.calls.map(([range]) => range)).toEqual(['7d', '24h'])
})

test('reliability shows provider health and cooldowns, also before the first check', async () => {
  const { page } = await open('/analysis/reliability')
  expect(page.text()).toContain('Provider health')
  await page.find('[aria-label="Show table: Routes in cooldown"]').trigger('click')
  expect(page.findAll('.timed tbody tr')[0].text()).toContain('No data')
  await page.find('[aria-label="Show table: Provider health"]').trigger('click')
  expect(page.findAll('.chart-table')[0].text()).toContain('Not checked')
  page.unmount()
  const none = await fakeTransport().getAnalysis('7d')
  none.health = { since: null, providers: [] }
  const { page: fresh } = await open('/analysis/reliability', { getAnalysis: async () => none })
  expect(fresh.find('.timed').text()).toContain('Nothing recorded in this time')
  expect(fresh.text()).toContain('The first check comes a minute after')
  fresh.unmount()
})

test('an analysis list shows 10 rows in its panel and every row on its own page, 50 at a time', async () => {
  const { page: panel } = await open('/analysis/tokens')
  expect(panel.findAll('.bar-list li')).toHaveLength(10)
  expect(panel.find('[aria-label="Show all 118: Tokens by model"]').attributes('href')).toBe('/analysis/token-models')
  panel.unmount()
  const { page: short } = await open('/analysis')
  expect(short.find('[aria-label^="Show all"]').exists()).toBe(false)
  short.unmount()
  const { page } = await open('/analysis/token-models')
  const rows = () => page.findAll('.bar-list li')
  const next = page.findAll('.pager button')[1]
  expect([rows().length, page.find('.pager').text()]).toEqual([50, expect.stringContaining('1–50 of 118')])
  await next.trigger('click')
  await next.trigger('click')
  expect([rows().length, page.find('.pager').text()]).toEqual([18, expect.stringContaining('101–118 of 118')])
  expect(next.attributes('disabled')).toBeDefined()
  // Bars stay in proportion to the first row of the first page.
  expect(rows()[0].find('.bar-track i').attributes('style')).toMatch(/width: [1-9]\.?\d*%/)
  page.unmount()
  for (const { path } of Object.values(LISTS)) {
    const { page: other, errors } = await open(path)
    expect(other.findAll('.bar-list li').length, path).toBeGreaterThan(0)
    expect(errors, path).toEqual([])
    other.unmount()
  }
})

test('chart axes end on clean numbers at or above the highest value', () => {
  expect(axis(1)).toEqual([0, .5, 1])
  expect(axis(37)).toEqual([0, 10, 20, 30, 40])
  expect(axis(9000)).toEqual([0, 5000, 10000])
  expect([change(110, 100), change(80, 100), change(5, 0), change(100, 100), points(.9, .95), points(null, .5)]).toEqual(['10% ↑', '20% ↓', undefined, 'Same', '5 pts ↓', undefined])
  expect([duration(640), duration(1500), duration(90_000), duration(null)]).toEqual(['640 ms', '1.5 s', '1.5 min', 'No data'])
})
