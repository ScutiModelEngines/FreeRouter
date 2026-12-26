import { watch } from 'vue'
import { APP } from '../app.config'

/** What `now` gave when this page last had its data, so a skeleton is as large as the content will be. */
export function remembered<T>(key: string, first: T, now: () => T | undefined): T {
  const name = `${APP.key}.shape.${key}`
  let last: T | null = null
  try { last = JSON.parse(localStorage.getItem(name) ?? 'null') } catch { /* blocked or damaged */ }
  watch(() => JSON.stringify(now()), (value) => {
    if (value === undefined) return
    try { localStorage.setItem(name, value) } catch { /* full or blocked */ }
  }, { immediate: true })
  return last ?? first
}
