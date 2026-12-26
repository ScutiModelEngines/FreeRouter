import { shallowRef } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import type { Router } from 'vue-router'
import { LISTS } from './analysis/list-info'
import { UnauthorizedError } from './api/api'
import type { AuthState, Transport } from './api/api'
import { isProviderId, providerLabel } from './dashboard/util'
import DashboardView from './views/DashboardView.vue'
import LoginView from './views/LoginView.vue'
import { THEME_KEY } from './ui/theme'

declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    /** Renders outside AppShell. */
    bare?: boolean
  }
}

const routes = [
  { path: '/', redirect: '/dashboard' },
  { path: '/dashboard', name: 'dashboard', component: DashboardView, meta: { title: 'Dashboard' } },
  { path: '/dashboard/:id', name: 'provider', component: () => import('./views/ProviderView.vue'), meta: { title: 'Provider' } },
  { path: '/models', name: 'models', component: () => import('./views/ModelsView.vue'), meta: { title: 'Models' } },
  { path: '/routes/:view(cooldowns)?', name: 'routes', component: () => import('./views/RoutesView.vue'), meta: { title: 'Routes' } },
  { path: '/media', name: 'media', component: () => import('./views/MediaView.vue'), meta: { title: 'Media' } },
  { path: '/playground/:kind?', name: 'playground', component: () => import('./views/PlaygroundView.vue'), meta: { title: 'Playground' } },
  { path: '/benchmark/:view(plan|results|history)?', name: 'benchmark', component: () => import('./views/BenchmarkView.vue'), meta: { title: 'Benchmark' } },
  ...Object.entries(LISTS).map(([kind, { path, title }]) => ({ path, component: () => import('./views/AnalysisListView.vue'), props: { kind }, meta: { title } })),
  { path: '/analysis/:view(speed|reliability|tokens|benchmarks)?', name: 'analysis', component: () => import('./views/AnalysisView.vue'), meta: { title: 'Analysis' } },
  { path: '/sessions/:id?', name: 'sessions', component: () => import('./views/SessionsView.vue'), meta: { title: 'Sessions' } },
  { path: '/connections', name: 'connections', component: () => import('./views/ConnectionsView.vue'), meta: { title: 'Connections' } },
  { path: '/keys', name: 'keys', component: () => import('./views/KeysView.vue'), meta: { title: 'Keys' } },
  { path: '/backups', name: 'backups', component: () => import('./views/BackupsView.vue'), meta: { title: 'Backups' } },
  { path: '/more', name: 'more', component: () => import('./views/MoreView.vue'), meta: { title: 'More' } },
  { path: '/login', name: 'login', component: LoginView, meta: { title: 'Log in', bare: true } },
  { path: '/setup', name: 'setup', component: () => import('./views/SetupView.vue'), meta: { title: 'First run', bare: true } },
  { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('./views/NotFoundView.vue'), meta: { title: 'Page not found' } },
]

/** A navigation that could not be completed; App shows it with a Retry button. */
export const failed = shallowRef<{ to: string; message: string } | null>(null)

/** Choices of this browser, not of the account, so signing out keeps them. */
const KEPT = ['freerouter.sidebar', THEME_KEY]
const SIGNED_OUT: AuthState = { setup: false, signed_in: false }
let auth: AuthState | undefined
let leaving = false

/** `next` only when it is one of the app's own pages, other than sign-in and setup. */
function usableNext(router: Router, next: unknown): string | undefined {
  if (typeof next !== 'string' || !next.startsWith('/') || next.startsWith('//') || next.includes('\\')) return
  const { name, params } = router.resolve(next)
  if (name === 'not-found' || name === 'login' || name === 'setup') return
  if (name === 'provider' && !isProviderId(String(params.id))) return
  return next
}

export function createAppRouter(api: Transport, base: string): Router {
  const router = createRouter({ history: createWebHistory(base), routes })
  const demo = new URLSearchParams(location.search).get('fake') === '1'

  router.beforeEach(async (to) => {
    if (demo && to.query.fake !== '1') return { path: to.path, query: { ...to.query, fake: '1' }, hash: to.hash, replace: true }
    // Asked again until signed in, so the navigation after sign-in or setup sees the new session.
    if (!auth?.signed_in) {
      try {
        auth = await api.getAuth(AbortSignal.timeout(10_000))
      } catch (error) {
        failed.value = { to: to.fullPath, message: error instanceof Error ? error.message : 'FreeRouter could not be reached.' }
        return false
      }
    }
    if (auth.setup) return to.name === 'setup' || '/setup'
    if (!auth.signed_in) {
      if (to.name === 'login') {
        if (to.query.next === undefined || usableNext(router, to.query.next)) return true
        const { next: _, ...query } = to.query
        return { path: '/login', query, replace: true }
      }
      const next = usableNext(router, to.fullPath)
      return { path: '/login', query: next ? { next } : {} }
    }
    if (to.name === 'login' || to.name === 'setup') return usableNext(router, to.query.next) ?? '/dashboard'
    return true
  })

  router.afterEach((to, _from, failure) => {
    document.documentElement.classList.remove('hydrating')
    if (failure) return
    failed.value = null
    const id = String(to.params.id ?? '')
    const title = to.name !== 'provider' ? to.meta.title : isProviderId(id) ? providerLabel(id) : 'Page not found'
    document.title = `${title} · FreeRouter`
  })
  // A lazy page that did not load.
  router.onError((_error, to) => {
    document.documentElement.classList.remove('hydrating')
    failed.value = { to: to.fullPath, message: 'This page could not be loaded.' }
  })
  return router
}

export function sessionEnded(router: Router) {
  // Calls that fail together find the session already marked as over.
  if (leaving || !auth?.signed_in) return
  auth = SIGNED_OUT
  void router.replace({ path: '/login', query: { next: router.currentRoute.value.fullPath } })
}

/** Throws when the server did not sign out. */
export async function signOut(api: Transport, router: Router) {
  if (leaving) return
  leaving = true
  try {
    try {
      await api.logout()
    } catch (error) {
      if (!(error instanceof UnauthorizedError)) throw error
    }
    auth = SIGNED_OUT
    // Leave first, so no mounted page writes its cache again.
    await router.replace('/login')
    for (const storage of [localStorage, sessionStorage]) {
      for (const key of Object.keys(storage)) {
        if (key.startsWith('freerouter.') && !KEPT.includes(key)) storage.removeItem(key)
      }
    }
  } finally {
    leaving = false
  }
}
