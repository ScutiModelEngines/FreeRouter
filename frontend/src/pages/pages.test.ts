import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { h } from 'vue'
import type { Component } from 'vue'
import { ApiError, transportKey } from '../api/api'
import type { Overview, SessionRow, Transport } from '../api/api'
import { fakeTransport } from '../api/fake'
import { problems } from '../notifications/problems'
import { narrow } from '../ui/narrow'
import { keyState, when } from '../dashboard/util'
import { byDay } from '../sessions/format'
import AppDialog from '../ui/AppDialog.vue'
import { axis, change, duration, points } from '../analysis/format'
import { LISTS } from '../analysis/list-info'
import AnalysisListPage from './AnalysisListPage.vue'
import AnalysisPage from './AnalysisPage.vue'
import type { BenchmarkSnapshot } from '../api/api'
import ExcludedRoutes from '../freemodels/ExcludedRoutes.vue'
import ScheduledRoutes from '../freemodels/ScheduledRoutes.vue'
import type { SelectedRoute } from '../freemodels/constants'
import RouteSelect from '../freemodels/RouteSelect.vue'
import RunSettings from '../freemodels/RunSettings.vue'
import PlanCoverage from '../freemodels/PlanCoverage.vue'
import RunResults from '../freemodels/RunResults.vue'
import BenchmarkPage from './BenchmarkPage.vue'
import ConnectionsPage from './ConnectionsPage.vue'
import DashboardPage from './DashboardPage.vue'
import KeysPage from './KeysPage.vue'
import LoginPage from './LoginPage.vue'
import MediaPage from './MediaPage.vue'
import ModelsPage from './ModelsPage.vue'
import PlaygroundPage from './PlaygroundPage.vue'
import ProviderPage from './ProviderPage.vue'
import RoutesPage from './RoutesPage.vue'
import SessionsPage from './SessionsPage.vue'
import SetupPage from './SetupPage.vue'

const PAGES: Record<string, Component> = {
  '/dashboard': DashboardPage, '/routes/:view(cooldowns)?': RoutesPage, '/dashboard/:id': ProviderPage, '/models': ModelsPage, '/benchmark/:view(plan|results|history)?': BenchmarkPage,
  '/analysis/:view(speed|reliability|tokens|benchmarks)?': AnalysisPage,
  '/media': MediaPage, '/playground/:kind?': PlaygroundPage, '/connections': ConnectionsPage, '/keys': KeysPage, '/sessions/:id?': SessionsPage, '/login': LoginPage, '/setup': SetupPage,
}

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  // jsdom has none of these.
  HTMLDialogElement.prototype.showModal = function () { this.open = true }
  HTMLDialogElement.prototype.close = function () { this.open = false; this.dispatchEvent(new Event('close')) }
  Blob.prototype.text = function () { return new Promise((resolve) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result)); reader.readAsText(this) }) }
  HTMLElement.prototype.showPopover = HTMLElement.prototype.hidePopover = () => {}
})
afterEach(() => { vi.useRealTimers(); document.body.innerHTML = '' })

async function open(path: string, changes: Partial<Transport> = {}, settled = true) {
  const api: Transport = { ...fakeTransport(), ...changes }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      ...Object.entries(PAGES).map(([route, component]) => ({ path: route, component })),
      ...Object.entries(LISTS).map(([kind, { path }]) => ({ path, component: AnalysisListPage, props: { kind } })),
    ],
  })
  await router.push(path)
  const errors: unknown[] = []
  const page = mount({ render: () => h(RouterView) }, {
    attachTo: document.body,
    global: { plugins: [router], provide: { [transportKey as symbol]: api }, config: { errorHandler: (error) => { errors.push(error) } } },
  })
  if (settled) await vi.waitFor(async () => { await flushPromises(); expect(page.text()).not.toMatch(/Loading/) })
  return { page, router, api, errors }
}

const signedOut = { getAuth: async () => ({ setup: false, signed_in: false }) }
const refuse = (status: number, text: string) => async () => { throw new ApiError(text, status) }

test('every signed-in page renders the demo data without an error', async () => {
  const expected: Record<string, string> = {
    '/dashboard': 'Active cooldowns', '/dashboard/omniroute': 'Open in new tab', '/dashboard/openllm': 'Open openllm.sh',
    '/models': 'Smart tiers', '/benchmark': 'Providers and routes', '/benchmark/history': 'Past benchmarks',
    '/connections': 'FreeLLMAPI dashboard login', '/keys': 'New key',
  }
  for (const [path, text] of Object.entries(expected)) {
    const { page, errors } = await open(path)
    expect(page.text(), path).toContain(text)
    expect(errors, path).toEqual([])
    page.unmount()
  }
})

test('connections: test all skips a provider without a key, and each key is added as its own account', async () => {
  const testConnection = vi.fn(async (id: string) => ({ ok: id !== 'omniroute', message: id === 'omniroute' ? 'refused' : 'Connected.' }))
  const saveConnection = vi.fn(async () => {})
  const addAccount = vi.fn(async () => {})
  const removeAccount = vi.fn(async () => {})
  const rows = await fakeTransport().listConnections()
  Object.assign(rows.find((row) => row.id === 'freeclaudecode')!, { has_key: false, accounts: [] })
  const { page } = await open('/connections', { testConnection, saveConnection, addAccount, removeAccount, listConnections: async () => rows })
  const card = (name: string) => page.findAll('.link-card').find((item) => item.find('h3').text() === name)!
  expect(card('FreeClaudeCode').text()).toContain('Needs a key')
  expect(card('OmniRoute').text()).toContain('Down')
  expect(card('OmniRoute').text()).toContain('Internal addresshttp://omniroute:20128Server port29651')
  expect(card('OpenLLM').text()).toContain('Addresshttps://www.openllm.shServer portNone')
  expect(card('OpenLLM').text()).not.toContain('Internal address')
  await page.findAll('button').find((button) => button.text() === 'Test all')!.trigger('click')
  await flushPromises()
  expect(testConnection.mock.calls.map(([id]) => id)).toEqual(['freellmapi', 'omniroute', 'openllm'])
  expect(card('OmniRoute').text()).toContain('Test failed')
  expect(card('OmniRoute').text()).toContain('refused')
  expect(card('FreeLLMAPI').text()).toContain('Connected')

  await page.find('[aria-label="Edit OmniRoute"]').trigger('click')
  const form = page.findAll('dialog form').find((item) => item.text().includes('OmniRoute connection'))!
  await form.trigger('submit')
  await flushPromises()
  expect(saveConnection).toHaveBeenLastCalledWith('omniroute', { url: 'http://omniroute:20128' })
  expect(card('OmniRoute').text()).not.toContain('refused')
  await page.find('[aria-label="Edit OmniRoute"]').trigger('click')
  // Save shows its result for a second.
  await vi.waitFor(() => expect(form.find('[data-pressing]').exists()).toBe(false), 3000)
  await form.find('input[autocomplete="new-password"]').setValue(' new ')
  await form.trigger('submit')
  await flushPromises()
  expect(addAccount).toHaveBeenLastCalledWith('omniroute', { key: 'new' })
  await vi.waitFor(() => expect(form.find('[data-pressing]').exists()).toBe(false), 3000)

  expect(card('OpenLLM').text()).toContain('Keys3 accounts')
  await page.find('[aria-label="Edit OpenLLM"]').trigger('click')
  const dialog = page.findAll('dialog form').find((item) => item.text().includes('OpenLLM connection'))!
  expect(dialog.text()).toContain('WorkAt its limit')
  await dialog.find('input[maxlength="40"]').setValue('Fourth')
  await dialog.find('input[autocomplete="new-password"]').setValue('k4')
  await dialog.find('[aria-label="Add account"]').trigger('click')
  await flushPromises()
  expect(addAccount).toHaveBeenLastCalledWith('openllm', { key: 'k4', name: 'Fourth' })
  await dialog.find('[aria-label="Remove Work"]').trigger('click')
  await page.findAll('button').find((button) => button.text() === 'Remove account')!.trigger('click')
  await flushPromises()
  expect(removeAccount).toHaveBeenLastCalledWith('openllm', 'a1')
})

test('dashboard tiles link to their provider, unknown numbers are words, a failed refresh keeps the data', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const overview = await fakeTransport().getOverview()
  overview.providers[0].available = null
  let calls = 0
  const { page } = await open('/dashboard', {
    getOverview: async () => { if (calls++) throw new ApiError('gone', 500); return overview },
  })
  expect(page.findAll('a.tile').map((tile) => tile.attributes('href')))
    .toEqual(overview.providers.map((provider) => `/dashboard/${provider.id}`))
  expect(page.find('a.tile').text()).toContain('Usable routesNo data')
  await vi.advanceTimersByTimeAsync(15_000)
  await flushPromises()
  expect(calls).toBe(2)
  expect(problems.value).toMatchObject([{ text: 'gone', stale: true }])
  expect(page.findAll('a.tile')).toHaveLength(overview.providers.length)
  page.unmount()
  await vi.advanceTimersByTimeAsync(60_000)
  expect(calls).toBe(2)
})

test('the dashboard warns about a provider that stays down', async () => {
  const { page } = await open('/dashboard')
  expect(page.findAll('.down a').map((link) => link.attributes('href'))).toEqual(['/dashboard/omniroute'])
  expect(page.find('.down').text()).toContain('OmniRoute is down. Checks started to fail 2 hours ago.')
  page.unmount()
  const overview = await fakeTransport().getOverview()
  const { page: fine } = await open('/dashboard', { getOverview: async () => ({ ...overview, providers: overview.providers.map((item) => ({ ...item, down_since: null })) }) })
  expect(fine.find('.down').exists()).toBe(false)
})

test('a provider page frames, proxies, reports a dead provider and refuses an unknown one', async () => {
  const overview = await fakeTransport().getOverview()
  for (const provider of overview.providers) provider.healthy = provider.id !== 'freellmapi'
  const getOverview = async () => overview
  const port = overview.providers.find((provider) => provider.id === 'omniroute')!.port
  const { page, router } = await open('/dashboard/omniroute', { getOverview })
  expect(page.find('iframe').attributes('src')).toBe(`http://localhost:${port}/`)
  await router.push('/dashboard/freeclaudecode')
  await flushPromises()
  expect(page.find('iframe').attributes('src')).toBe('http://localhost:3000/admin')
  await router.push('/dashboard/freellmapi')
  await flushPromises()
  expect(page.find('iframe').exists()).toBe(false)
  expect(page.text()).toContain('is not answering')
  await router.push('/dashboard/constructor')
  await flushPromises()
  expect(page.text()).toContain('Page not found')
})

test('sign-in follows only its own paths and shows a wrong password at the field', async () => {
  const targets = { '/models': '/models', '//evil.invalid': '/dashboard', 'https://evil.invalid': '/dashboard', '/\\evil.invalid': '/dashboard' }
  for (const [next, target] of Object.entries(targets)) {
    const { page, router } = await open('/login?next=' + encodeURIComponent(next), { ...signedOut, login: async () => {} })
    await page.find('input').setValue('some password')
    await page.find('form').trigger('submit')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe(target)
    page.unmount()
  }
  const { page } = await open('/login', { ...signedOut, login: refuse(401, 'Wrong password.') })
  await page.find('input').setValue('some password')
  await page.find('form').trigger('submit')
  await flushPromises()
  expect(page.find('#' + page.find('input').attributes('aria-describedby')).text()).toBe('Wrong password.')
})

test('setup is only for the first run and needs matching passwords', async () => {
  const done = await open('/setup', signedOut)
  await flushPromises()
  expect(done.router.currentRoute.value.path).toBe('/login')
  done.page.unmount()

  const setup = vi.fn(async () => {})
  const { page, router } = await open('/setup', { getAuth: async () => ({ setup: true, signed_in: false }), setup })
  const [code, password, repeat] = page.findAll('input')
  await code.setValue(' abc ')
  await password.setValue('a long password')
  await repeat.setValue('another')
  await page.find('form').trigger('submit')
  expect(setup).not.toHaveBeenCalled()
  await repeat.setValue('a long password')
  await page.find('form').trigger('submit')
  await flushPromises()
  expect(setup).toHaveBeenCalledWith('abc', 'a long password')
  expect(router.currentRoute.value.path).toBe('/dashboard')
})

test('the connect panel gives the address and header of the chosen API', async () => {
  const { page } = await open('/keys')
  const values = () => page.findAll('.connect code').map((code) => code.text())
  expect(values()[1]).toBe('x-api-key')
  const anthropic = values()[0]
  await page.findAll('.connect [role=tab]')[1].trigger('click')
  expect(values()).toEqual([`${anthropic}/v1`, 'Authorization: Bearer'])
  await page.find('button[aria-label="Setup examples"]').trigger('click')
  const examples = () => page.findAll('dialog[open] pre').map((block) => JSON.parse(block.text()))
  expect(examples().map((example) => example.provider.freerouter.options.baseURL)).toEqual([`${anthropic}/v1`, `${anthropic}/v1`])
  await page.findAll('.connect [role=tab]')[0].trigger('click')
  expect(examples().map((example) => example.env.ANTHROPIC_BASE_URL)).toEqual([anthropic])
})

test('a new key shows once, cannot be dismissed by accident, and is gone after Done', async () => {
  const { page } = await open('/keys', {
    createClient: async ({ name }) => ({ id: 'x', name, created: 1, last_used: null, token: 'fr_mock' }),
  })
  await page.findAll('button').find((button) => button.text().startsWith('New key'))!.trigger('click')
  await page.find('dialog[open] input').setValue('bridge')
  await page.find('dialog[open] form').trigger('submit')
  await flushPromises()
  const dialog = page.find('dialog[open]')
  expect((dialog.find('input').element as HTMLInputElement).value).toBe('fr_mock')
  await dialog.trigger('cancel')
  expect((dialog.element as HTMLDialogElement).open).toBe(true)
  await dialog.find('button.primary').trigger('click')
  await flushPromises()
  expect((dialog.element as HTMLDialogElement).open).toBe(false)
  expect(page.html()).not.toContain('fr_mock')
})

test('editing a key sends its expiry only when it changed, and rotating shows the new key once', async () => {
  const { page, api } = await open('/keys')
  const update = vi.spyOn(api, 'updateClient')
  const fields = () => page.findAll('dialog[open] input')
  await page.find('button[aria-label="Edit: Demo script"]').trigger('click')
  await flushPromises()
  expect(fields().map((field) => (field.element as HTMLInputElement).value)).toEqual(['Demo script', '30', '29'])
  await fields()[0].setValue('Laptop')
  await fields()[1].setValue('')
  await page.find('dialog[open] form').trigger('submit')
  await flushPromises()
  expect(update).toHaveBeenLastCalledWith('demo0002', { name: 'Laptop', rate: null })
  expect(page.find('dialog[open]').exists()).toBe(false)
  expect(page.text()).toContain('Laptop')

  await page.find('button[aria-label="Rotate: Laptop"]').trigger('click')
  await page.find('dialog[open] button.error').trigger('click')
  await flushPromises()
  expect(page.findAll('dialog[open]')).toHaveLength(1)
  expect((fields()[0].element as HTMLInputElement).value).toContain('ROTATED')
  await page.find('dialog[open] button.primary').trigger('click')
  expect(page.html()).not.toContain('ROTATED')
})

test('a key card says when its key expires', () => {
  const now = 1_000_000_000
  const state = (last_used: number | null, expires?: number) => keyState({ id: 'x', name: 'x', created: 0, last_used, expires }, now).text
  expect([state(1), state(null), state(1, now + 30 * 86400), state(1, now + 86400), state(1, now)])
    .toEqual(['Active', 'Not used yet', 'Active', 'Expires soon', 'Expired'])
})

test('a dialog without the dismissible prop closes on Escape', async () => {
  const dialog = mount(AppDialog, { props: { open: true }, attachTo: document.body })
  await dialog.trigger('cancel')
  expect(dialog.emitted('update:open')).toEqual([[false]])
})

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
  await settings.find('input[name=parallel]').setValue('9')
  await settings.find('input[name=timeout_seconds]').setValue('120')
  expect(settings.findAll('output').map((item) => item.text())).toEqual(['All', '120', '9'])
  expect(settings.vm.read()).toMatchObject({ cap: null, timeout: 120, parallel: 9 })
  await settings.find('input[name=max_requests]').setValue('40')
  expect(settings.vm.read().cap).toBe(40)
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
  await page.get('[aria-label="Show the session list"]').trigger('click')
  expect(page.get('.sessions-page').classes()).not.toContain('focused')
  page.unmount()
})

test('sessions are grouped by day', () => {
  const at = (day: number, hour: number) => ({ last_at: new Date(2026, 5, day, hour).getTime() / 1000 }) as SessionRow
  const days = byDay([at(10, 9), at(10, 1), at(9, 23), at(2, 5)], new Date(2026, 5, 10, 12))
  expect(days.map((day) => day.rows.length)).toEqual([2, 1, 1])
  expect(days.slice(0, 2).map((day) => day.title)).toEqual(['Today', 'Yesterday'])
})

test('the add button of the other named models opens the evidence form, which saves', async () => {
  const putFreeModelsEvidence = vi.fn(fakeTransport().putFreeModelsEvidence)
  const { page } = await open('/models', { putFreeModelsEvidence })
  expect(page.text()).not.toContain('Routes found per provider')
  const dialog = page.findAll('dialog').find((item) => item.text().includes('Add route evidence'))!
  expect(dialog.element.open).toBe(false)
  await page.find('button[aria-label="Add route evidence"]').trigger('click')
  await flushPromises()
  expect(dialog.element.open).toBe(true)
  await dialog.find('form').trigger('submit')
  expect(dialog.text()).toContain("Enter the route's model ID.")
  const [route] = (await fakeTransport().getFreeModels()).candidates
  await dialog.findAll('.menu button').find((item) => item.text() === 'FreeLLMAPI')!.trigger('click')
  expect(dialog.find('[aria-label="Provider: FreeLLMAPI"]').exists()).toBe(true)
  await dialog.findAll('.menu button').find((item) => item.text() === 'Light')!.trigger('click')
  await dialog.find('input[name=model_id]').setValue(route.model_id)
  await dialog.find('input[name=upstream_id]').setValue(route.upstream_id)
  await dialog.find('input[name=free_verified_until]').setValue(new Date(Date.now() + 172_800_000).toISOString().slice(0, 16))
  await dialog.find('form').trigger('submit')
  await vi.waitFor(() => expect(dialog.text()).toContain(`Evidence saved for ${route.model_id}.`))
  expect(putFreeModelsEvidence).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ router: 'freellmapi', tier: 'light' }))
})

test('the expired warning renews every assignment and goes away', async () => {
  const api = fakeTransport()
  const renewFreeModelsEvidence = vi.fn(api.renewFreeModelsEvidence)
  const { page } = await open('/models', { getFreeModels: api.getFreeModels, renewFreeModelsEvidence })
  const renew = () => page.findAll('button').find((button) => button.text() === 'Renew all, no expiry')
  await renew()!.trigger('click')
  await vi.waitFor(async () => { await flushPromises(); expect(renew()).toBeUndefined() })
  expect(renewFreeModelsEvidence).toHaveBeenCalledOnce()
})

test('models: a first visit starts with the last list of the server, a later one with the saved list', async () => {
  const api = fakeTransport()
  const never = new Promise<never>(() => {})
  const getFreeModels = vi.fn((off?: boolean, signal?: AbortSignal, cached?: boolean) => cached ? api.getFreeModels(off, signal) : never)
  const first = await open('/models', { getFreeModels })
  expect(first.page.findAll('.smart-tier-list .model-card')).toHaveLength(4)
  expect(getFreeModels.mock.calls.map((call) => call[2])).toEqual([true, undefined])
  first.page.unmount()

  const setItem = vi.spyOn(Storage.prototype, 'setItem').mockImplementationOnce(() => { throw new Error('full') })
  const { page: fresh } = await open('/models') // too big to save whole: the candidates are left out
  await vi.waitFor(() => expect(JSON.parse(localStorage.getItem('freerouter.models')!).candidates).toEqual([]))
  setItem.mockRestore()
  fresh.unmount()

  getFreeModels.mockClear()
  const later = await open('/models', { getFreeModels })
  expect(later.page.findAll('.smart-tier-list .model-card')).toHaveLength(4)
  expect(getFreeModels.mock.calls.map((call) => call[2])).toEqual([undefined])
  later.page.unmount()
})

test('the dashboard shows every provider and its labels while loading, then five routes per list', async () => {
  let answer!: (overview: Overview) => void
  const overview = await fakeTransport().getOverview()
  const { page } = await open('/dashboard', { getOverview: () => new Promise<Overview>((resolve) => { answer = resolve }) }, false)
  expect(page.findAll('a.tile').map((tile) => tile.attributes('href'))).toEqual(overview.providers.map((provider) => `/dashboard/${provider.id}`))
  expect(page.find('a.tile').text()).toContain('Usable routes')
  expect(page.find('a.tile .dash-value').exists()).toBe(true)
  answer(overview)
  await vi.waitFor(() => expect(page.find('.dash-value').exists()).toBe(false))
  expect(page.findAll('.dash-panels section:not(.keys) .brief-list').map((list) => list.findAll('li').length)).toEqual([5, 5])
  expect(page.get('.dash-panels .brief-list li').element.textContent).toBe(overview.recent_routes[0].model + when(overview.recent_routes[0].last_used_at))
  expect(page.text()).toContain('Smart tiers')
  expect(page.findAll('.dash-panels section:not(.keys) a.icon-button').map((link) => link.attributes('href'))).toEqual(['/routes', '/routes/cooldowns'])
})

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

test('media: cards stand in groups, and one that needs a model asks for it at once', async () => {
  const { page, router } = await open('/media')
  const group = (name: string) => page.findAll(`.media-group[aria-label="${name}"] .media-card`)
  await vi.waitFor(() => expect(page.findAll('.media-group h3').map((title) => title.text())).toEqual(['Needs setup', 'Available', 'Unavailable']))
  expect(['Needs setup', 'Available', 'Unavailable'].map((name) => group(name).length)).toEqual([2, 6, 1])
  await group('Needs setup')[0].trigger('click')
  await vi.waitFor(() => expect(page.findAll('.option')).toHaveLength(3)) // no Automatic: vectors do not mix
  await page.findAll('.option')[0].trigger('click')
  await vi.waitFor(() => expect(group('Available')).toHaveLength(7))
  expect(group('Available')[0].text()).toContain('bge-m3')
  await group('Unavailable')[0].trigger('click')
  await page.findAll('.dialog-actions button').find((button) => button.text() === 'Test')!.trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/playground/video')
  page.unmount()
})

test('playground: every kind has its own example, runs, and keeps its input and answer', async () => {
  const { page, router } = await open('/playground/rerank')
  const field = () => page.find('.inputs :is(input, textarea)')
  const answer = () => page.find('.answer').text()
  const show = async (kind: string) => { await router.push(`/playground/${kind}`); await flushPromises() }
  expect((field().element as HTMLInputElement).value).toBe('What do cats eat?')
  await field().setValue('What do dogs do?')
  await page.find('form').trigger('submit')
  await show('decision') // the rerank test goes on
  expect((field().element as HTMLTextAreaElement).value).toBe('My order arrived broken, I want my money back.')
  await page.find('form').trigger('submit')
  await vi.waitFor(() => expect(answer()).toContain('answered in'), 3000)
  await show('rerank')
  await vi.waitFor(() => expect(answer()).toContain('0.980'), 3000)
  expect((field().element as HTMLInputElement).value).toBe('What do dogs do?')

  await show('transcription')
  await page.find('form').trigger('submit')
  expect(answer()).toBe('Choose a file first.')
  await show('video')
  await page.find('form').trigger('submit')
  await vi.waitFor(() => expect(answer()).toContain('limit exhausted'), 3000)
  page.unmount()
})

test('playground: one button names the kind, its menu opens the others', async () => {
  const { page, router } = await open('/playground')
  expect(page.get('.play-kind').text()).toBe('Chat')
  await vi.waitFor(() => expect(page.findAll('.kind')).toHaveLength(10))
  await page.findAll('.kind').find((button) => button.text() === 'Rerank')!.trigger('click')
  await vi.waitFor(() => expect(page.get('.play-kind').text()).toBe('Rerank'))
  expect(router.currentRoute.value.path).toBe('/playground/rerank')
  page.unmount()
})

test('playground: chat streams, keeps its turns, gives a failed question back and can be stopped', async () => {
  const chat = vi.fn(fakeTransport().chat)
  const { page, router } = await open('/playground', { chat })
  const button = (label: string) => page.findAll('.chat button').find((item) => item.text() === label || item.attributes('aria-label') === label)!
  const send = async (text: string) => { await page.find('.chat textarea').setValue(text); await page.find('.chat form').trigger('submit') }
  const field = () => (page.find('.chat textarea').element as HTMLTextAreaElement).value
  expect(page.get('.model-pick').text()).toBe('Standard') // the demo has no route on Light
  await send('one two')
  await router.push('/playground/rerank') // the answer goes on
  await flushPromises()
  await router.push('/playground/chat')
  await vi.waitFor(() => expect(page.find('.thread').text()).toMatch(/demo\/slow-1 did not answer \(17.0 s\).*message 1: one two.*OmniRoute · demo\/chat-1:free/s), 3000)

  await send('fail')
  await vi.waitFor(() => expect(page.find('.chat [role=alert]').text()).toMatch(/no route answered.*slow-1 did not answer.*chat-1:free is at its limit/), 3000)
  expect(page.findAll('.message')).toHaveLength(2)
  expect(field()).toBe('fail')

  await send('again')
  expect(chat.mock.lastCall![1].map((message) => message.role)).toEqual(['user', 'assistant', 'user'])
  await vi.waitFor(() => expect(page.findAll('.message')[3].text()).toContain('Demo'), 3000)
  await button('Stop').trigger('click')
  await vi.waitFor(() => expect(page.findAll('.message')[3].text()).toContain('Stopped after'), 3000)
  await button('New chat').trigger('click')
  expect(page.findAll('.message')).toHaveLength(0)
  page.unmount()
})

test('playground: chat starts on Light when Light has a route', async () => {
  const choices = await fakeTransport().getFreeModelsChoices()
  const models = choices.models.map((model) => ({ ...model, available: true }))
  const { page } = await open('/playground', { getFreeModelsChoices: async () => ({ ...choices, models }) })
  const picker = page.get('.model-pick')
  expect(picker.text()).toBe('Light')
  await picker.trigger('click')
  const rows = () => page.findAll('.model-menu button').map((button) => button.text())
  expect(rows()).toHaveLength(models.length)
  expect(page.findAll('.model-menu .heading').map((item) => item.text())).toEqual(['Smart tiers', 'Pinned models', 'Other models'])
  await page.get('.model-menu input').setValue('no such model')
  expect(page.get('.model-menu').text()).toContain('No models match this search.')
  await page.get('.model-menu input').setValue(' HEAVY')
  expect(rows()).toEqual(['Heavy'])
  await page.get('.model-menu input').trigger('keydown', { key: 'Enter' })
  expect(picker.text()).toBe('Heavy')
  page.unmount()
})

test('playground: a kind without a model asks for one, then runs', async () => {
  const { page } = await open('/playground/embedding')
  await page.findAll('form button').find((item) => item.text() === 'Choose model')!.trigger('click')
  await vi.waitFor(() => expect(page.findAll('.option')).toHaveLength(3))
  await page.findAll('.option')[0].trigger('click')
  await vi.waitFor(() => expect(page.find('form .primary').attributes('aria-label')).toBe('Run test'))
  await page.find('form').trigger('submit')
  await vi.waitFor(() => expect(page.find('.answer').text()).toContain('One vector of 1024 numbers.'), 3000)
  page.unmount()
})
