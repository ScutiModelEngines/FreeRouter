import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, vi } from 'vitest'
import { h } from 'vue'
import type { Component } from 'vue'
import { RouterView, createMemoryHistory, createRouter } from 'vue-router'
import { LISTS } from '../analysis/list-info'
import { ApiError, transportKey } from '../api/api'
import type { Transport } from '../api/api'
import { fakeTransport } from '../api/fake'
import AnalysisListView from './AnalysisListView.vue'
import AnalysisView from './AnalysisView.vue'
import BackupsView from './BackupsView.vue'
import BenchmarkView from './BenchmarkView.vue'
import ConnectionsView from './ConnectionsView.vue'
import DashboardView from './DashboardView.vue'
import KeysView from './KeysView.vue'
import LoginView from './LoginView.vue'
import MediaView from './MediaView.vue'
import ModelsView from './ModelsView.vue'
import PlaygroundView from './PlaygroundView.vue'
import ProviderView from './ProviderView.vue'
import RoutesView from './RoutesView.vue'
import SessionsView from './SessionsView.vue'
import SetupView from './SetupView.vue'

const VIEWS: Record<string, Component> = {
  '/dashboard': DashboardView, '/routes/:view(cooldowns)?': RoutesView, '/dashboard/:id': ProviderView, '/models': ModelsView, '/benchmark/:view(plan|results|history)?': BenchmarkView,
  '/analysis/:view(speed|reliability|tokens|benchmarks)?': AnalysisView,
  '/media': MediaView, '/playground/:kind?': PlaygroundView, '/connections': ConnectionsView, '/keys': KeysView, '/backups': BackupsView, '/sessions/:id?': SessionsView, '/login': LoginView, '/setup': SetupView,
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

export async function open(path: string, changes: Partial<Transport> = {}, settled = true) {
  const api: Transport = { ...fakeTransport(), ...changes }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      ...Object.entries(VIEWS).map(([route, component]) => ({ path: route, component })),
      ...Object.entries(LISTS).map(([kind, { path }]) => ({ path, component: AnalysisListView, props: { kind } })),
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

export const signedOut = { getAuth: async () => ({ setup: false, signed_in: false }) }
export const refuse = (status: number, text: string) => async () => { throw new ApiError(text, status) }
