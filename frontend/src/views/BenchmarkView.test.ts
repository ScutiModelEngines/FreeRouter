import { mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { transportKey } from '../api/api'
import type { BenchmarkSnapshot } from '../api/api'
import { fakeTransport } from '../api/fake'
import ExcludedRoutes from '../freemodels/ExcludedRoutes.vue'
import PlanCoverage from '../freemodels/PlanCoverage.vue'
import RouteSelect from '../freemodels/RouteSelect.vue'
import RunResults from '../freemodels/RunResults.vue'
import RunSettings from '../freemodels/RunSettings.vue'
import ScheduledRoutes from '../freemodels/ScheduledRoutes.vue'
import type { SelectedRoute } from '../freemodels/constants'
import { open } from './testing'

test('a cancelled benchmark continues, from Results or from the history', async () => {
  const api = fakeTransport()
  const { preview_id } = await api.previewFreeModelsBenchmark([], null, 5)
  const { id } = await api.startFreeModelsBenchmark(preview_id)
  await api.getFreeModelsBenchmark(id)
  await api.cancelFreeModelsBenchmark(id)
  const { page, router } = await open(`/benchmark/history?run=${id}`, api)
  const button = (text: string) => page.findAll('button').find((item) => item.text().startsWith(text) && !item.attributes('hidden'))
  await vi.waitFor(() => expect(button('Continue run')).toBeDefined())
  await button('Continue run')!.trigger('click')
  await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/benchmark/results'))
  await vi.waitFor(() => expect(page.text()).toContain('Testing routes'))
  await button('Cancel run')!.trigger('click')
  await vi.waitFor(() => expect(button('Continue run')).toBeDefined())
  await button('Continue run')!.trigger('click')
  await vi.waitFor(() => expect(page.text()).toContain('Completed · 3 of 3 routes tested'))
  sessionStorage.clear()
  page.unmount()
})

test('a stopped benchmark continues from its row in the history', async () => {
  const api = fakeTransport()
  const { preview_id } = await api.previewFreeModelsBenchmark([], null, 5)
  const { id } = await api.startFreeModelsBenchmark(preview_id)
  await api.cancelFreeModelsBenchmark(id)
  const { page, router } = await open('/benchmark/history', api)
  await vi.waitFor(() => expect(page.findAll('button[aria-label^="Continue run:"]')).toHaveLength(1))
  await page.get('button[aria-label^="Continue run:"]').trigger('click')
  await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/benchmark/results'))
  await vi.waitFor(() => expect(page.text()).toContain('Testing routes'))
  sessionStorage.clear()
  page.unmount()
})

test('a stopped benchmark continues from its details, which stay open until it runs', async () => {
  const api = fakeTransport()
  const { preview_id } = await api.previewFreeModelsBenchmark([], null, 5)
  const { id } = await api.startFreeModelsBenchmark(preview_id)
  await api.cancelFreeModelsBenchmark(id)
  let go = () => {}
  const held = new Promise<void>((resolve) => { go = resolve })
  const { continueFreeModelsBenchmark } = api
  api.continueFreeModelsBenchmark = async (run) => { await held; return continueFreeModelsBenchmark(run) }
  const { page, router } = await open('/benchmark/history', api)
  const rows = () => page.findAll('[aria-label="Past benchmarks"] .row-open')
  const actions = () => page.findAll('.dialog-actions button').map((item) => item.text()).filter((text) => /Continue run|See results/.test(text))
  await vi.waitFor(() => expect(rows()).toHaveLength(2))
  await rows()[1].trigger('click')
  expect(actions()).toEqual(['See results'])
  await rows()[0].trigger('click')
  expect(actions()).toEqual(['Continue run', 'See results'])
  const button = page.findAll('.dialog-actions button').find((item) => item.text() === 'Continue run')!
  await button.trigger('click')
  expect(button.text()).toBe('Continuing')
  expect(button.element.closest('dialog')!.open).toBe(true)
  go()
  await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/benchmark/results'))
  sessionStorage.clear()
  page.unmount()
})

test('past results load behind their row button, and a second press changes nothing', async () => {
  const api = fakeTransport()
  let go = () => {}
  const held = new Promise<void>((resolve) => { go = resolve })
  const load = vi.fn(api.getFreeModelsBenchmark)
  api.getFreeModelsBenchmark = async (id, signal) => { await held; signal?.throwIfAborted(); return load(id, signal) }
  const { page, router } = await open('/benchmark/history', api)
  await vi.waitFor(() => expect(page.find('button[aria-label^="See results:"]').exists()).toBe(true))
  const button = page.get('button[aria-label^="See results:"]')
  await button.trigger('click')
  await button.trigger('click')
  expect(button.find('.spinner').exists()).toBe(true)
  go()
  await vi.waitFor(() => expect(router.currentRoute.value.query.run).toBeDefined())
  await vi.waitFor(() => expect(page.text()).toContain('Back to history'))
  expect(load).toHaveBeenCalledTimes(1)
  page.unmount()
})

test('live results find an active benchmark without a saved run ID', async () => {
  const api = fakeTransport()
  const { preview_id } = await api.previewFreeModelsBenchmark([], null, 5)
  const { id } = await api.startFreeModelsBenchmark(preview_id)
  const { page } = await open('/benchmark/results', api)
  await vi.waitFor(() => expect(page.text()).toContain('Testing routes'))
  expect(page.get('button[aria-busy="false"]').text()).toBe('Cancel run')
  expect(sessionStorage.getItem('freerouter.benchmark-run')).toBe(id)
  page.unmount()
})

test('starting while another tab is running opens the existing benchmark', async () => {
  const api = fakeTransport()
  const { page, router } = await open('/benchmark/plan', api)
  const button = (text: string) => page.findAll('button').find((item) => item.text().startsWith(text))!
  await button('Preview routing plan').trigger('click')
  await vi.waitFor(() => expect(button('Start benchmark').attributes('disabled')).toBeUndefined())
  const { preview_id } = await api.previewFreeModelsBenchmark([], null, 5)
  const { id } = await api.startFreeModelsBenchmark(preview_id)
  await button('Start benchmark').trigger('click')
  await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/benchmark/results'))
  expect(page.text()).toContain('Testing routes')
  expect(sessionStorage.getItem('freerouter.benchmark-run')).toBe(id)
  page.unmount()
})

test('a benchmark goes from the plan to its results, and a past run opens from the history', async () => {
  const { page, router } = await open('/benchmark/plan')
  const button = (text: string) => page.findAll('button').find((item) => item.text().startsWith(text))!
  await button('Preview routing plan').trigger('click')
  await vi.waitFor(() => expect(button('Start benchmark').attributes('disabled')).toBeUndefined())
  await button('Start benchmark').trigger('click')
  await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/benchmark/results'))
  await router.push('/benchmark/history')
  await vi.waitFor(() => expect(page.find('a[title="Benchmark"]').attributes('href')).toBe('/benchmark/results'))
  await vi.waitFor(() => expect(page.find('[aria-label="Past benchmarks"] .row-open').exists()).toBe(true))
  await page.find('[aria-label="Past benchmarks"] .row-open').trigger('click')
  await page.findAll('dialog .primary').find((item) => item.text() === 'See results')!.trigger('click')
  await vi.waitFor(() => expect(page.text()).toContain('Benchmark of'))
  expect(router.currentRoute.value.query.run).toBe('bench_demo0')
  page.unmount()
})

test('plan coverage counts only ready models and writes each missing reason once', () => {
  const item = (label: string, status: string, reasons: string[] = []) => ({ id: label, label, status, reasons })
  const panel = mount(PlanCoverage, { props: { coverage: [
    item('Light', 'Ready'), item('Heavy', 'Test scheduled'), item('A', 'Not listed'), item('B', 'Not listed'),
    item('C', 'No eligible route', ['Route is paid.']),
  ] } })
  const names = (label: string) => panel.findAll(`ul[aria-label="${label}"] li`).map((row) => row.text())
  expect(panel.find('.coverage-lead').text()).toContain('1 of 5')
  expect(names('Ready')).toEqual(['Light'])
  expect(names('This run will test')).toEqual(['Heavy'])
  expect(panel.find('summary').text()).toBe('Not ready (3)')
  expect(panel.findAll('details h5').map((row) => row.text())).toEqual(['Not listed', 'No eligible route. Route is paid'])
  expect(names('Not listed')).toEqual(['A', 'B'])
})

test('benchmark results show 50 rows per page, and a live run stays on its newest page', async () => {
  const run = (id: string, state: string, count: number) => ({
    id, state, attempted: count, planned_routes: 200,
    results: Array.from({ length: count }, (_, index) => ({ router: 'omniroute', model_id: `${id}-${index + 1}`, attempts: 1, passed: true })),
  }) as unknown as BenchmarkSnapshot
  const panel = mount(RunResults, { props: { title: 'Results', snapshot: run('live', 'running', 50), waiting: false, error: '' } })
  const rows = () => panel.findAll('tbody tr').map((row) => row.get('.row-open').text())
  const press = (text: string) => panel.findAll('.pager button').find((item) => item.text() === text)!.trigger('click')
  expect(rows()).toHaveLength(50)
  expect(panel.find('.pager').exists()).toBe(false)
  await panel.setProps({ snapshot: run('live', 'running', 52) })
  expect(rows()).toEqual(['live-51', 'live-52'])
  await press('Previous')
  await panel.setProps({ snapshot: run('live', 'running', 120) })
  expect(rows()[0]).toBe('live-1')
  await panel.setProps({ snapshot: run('past', 'completed', 120) })
  expect(rows()[0]).toBe('past-1')
  await press('Next')
  expect(rows()[0]).toBe('past-51')
  panel.unmount()
})

test('the benchmark sliders show their numbers and give them to the plan, and the end of the cap means no cap', async () => {
  const settings = mount(RunSettings)
  expect(settings.vm.read()).toMatchObject({ cap: null, timeout: 60, parallel: 16 })
  await settings.find('input[name=parallel]').setValue('9')
  await settings.find('input[name=timeout_seconds]').setValue('120')
  expect(settings.findAll('output').map((item) => item.text())).toEqual(['All', '120', '9'])
  expect(settings.vm.read()).toMatchObject({ cap: null, timeout: 120, parallel: 9 })
  await settings.find('input[name=max_requests]').setValue('42')
  expect(settings.vm.read().cap).toBe(42)
  expect(settings.emitted('changed')).toHaveLength(3)
  settings.unmount()
})

test('excluded routes of a plan show 50 rows per page', async () => {
  const routes = Array.from({ length: 60 }, (_, index) => ({ router: 'omniroute', model_id: `model-${index + 1}`, reason: 'Route is paid.' }))
  const list = mount(ExcludedRoutes, { props: { routes, reasons: [['Route is paid.', 60]] } })
  expect(list.text()).toContain('Excluded routes (60)')
  expect(list.findAll('tbody tr')).toHaveLength(50)
  await list.findAll('.pager button')[1].trigger('click')
  expect(list.findAll('tbody tr')).toHaveLength(10)
  expect(list.find('tbody').text()).toContain('model-51')
  list.unmount()
})

test('benchmark setup lists 50 routes per page, and a search starts at the first page and keeps the selection', async () => {
  const data = await fakeTransport().getFreeModels()
  const candidates = Array.from({ length: 120 }, (_, index) => ({ ...data.candidates[0], model_id: `model-${index + 1}` }))
  const selected = new Map<string, SelectedRoute>()
  const list = mount(RouteSelect, {
    props: { data: { ...data, candidates }, loading: false, selected, off: new Set<string>(), reload: async () => {} },
    global: { provide: { [transportKey as symbol]: fakeTransport() }, stubs: { RouterLink: true } },
  })
  const names = () => list.findAll('.freemodels-route-card strong').map((item) => item.text())
  expect([names().length, list.find('.pager').text()]).toEqual([50, expect.stringContaining('1–50 of 120')])
  await list.findAll('.pager button')[1].trigger('click')
  expect(names()[0]).toBe('model-51')
  await list.find('.freemodels-route-card input').setValue(true)
  await list.find('input[type=search]').setValue('model-1')
  expect(names()[0]).toBe('model-1')
  expect([...selected.values()].map((route) => route.model_id)).toEqual(['model-51'])
  list.unmount()
})

test('scheduled routes of a plan show 50 rows per page', async () => {
  const routes = Array.from({ length: 60 }, (_, index) => ({ router: 'omniroute', model: `model-${index + 1}`, pricing: 'Free verified', use: 'Can qualify for Smart', href: '', checked: '' }))
  const list = mount(ScheduledRoutes, { props: { routes } })
  expect(list.findAll('tbody tr')).toHaveLength(50)
  await list.findAll('.pager button')[1].trigger('click')
  expect(list.findAll('tbody tr')).toHaveLength(10)
  expect(list.find('tbody').text()).toContain('model-51')
  list.unmount()
})
