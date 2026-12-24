import { beforeEach, expect, test, vi } from 'vitest'
import html from '../../index.html?raw'

const root = document.documentElement
beforeEach(() => { localStorage.clear(); delete root.dataset.theme; vi.resetModules() })

async function start(systemDark = false) {
  let onChange = (_: { matches: boolean }) => {}
  vi.stubGlobal('matchMedia', () => ({ matches: systemDark, addEventListener: (_: string, listener: typeof onChange) => { onChange = listener } }))
  const module = await import('./theme')
  module.trackTheme()
  return { ...module, setSystem: (matches: boolean) => onChange({ matches }) }
}

test('system follows the device, a choice is saved and stays', async () => {
  const { theme, dark, setSystem, THEME_KEY } = await start(true)
  expect([theme.value, dark.value, root.dataset.theme]).toEqual(['system', true, undefined])
  setSystem(false)
  expect(dark.value).toBe(false)
  theme.value = 'dark'
  setSystem(false)
  expect([dark.value, root.dataset.theme, localStorage.getItem(THEME_KEY)]).toEqual([true, 'dark', 'dark'])
  theme.value = 'system'
  expect([dark.value, root.dataset.theme, localStorage.getItem(THEME_KEY)]).toEqual([false, undefined, null])
})

test('another tab changes it, and a broken saved value counts as system', async () => {
  const { theme, THEME_KEY } = await start()
  localStorage.setItem(THEME_KEY, 'dark')
  dispatchEvent(new StorageEvent('storage', { key: THEME_KEY }))
  expect(root.dataset.theme).toBe('dark')
  localStorage.setItem(THEME_KEY, 'pink')
  dispatchEvent(new StorageEvent('storage', { key: THEME_KEY }))
  expect(theme.value).toBe('system')
})

test('index.html reads the key that the app saves', async () => {
  const { THEME_KEY } = await start()
  expect(html).toContain(`localStorage.getItem('${THEME_KEY}')`)
})
