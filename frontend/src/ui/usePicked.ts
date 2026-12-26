import { computed, shallowRef } from 'vue'

type Key = string | number

/** Choosing several rows of a DataTable: give it `picked`, and `toggle` for its `pick` event. */
export function usePicked<T>(rows: () => T[] | undefined, key: (row: T) => Key) {
  /** Undefined while the rows open as usual. */
  const picked = shallowRef<ReadonlySet<Key>>()
  // Only rows that still exist count.
  const chosen = computed(() => rows()?.filter((row) => picked.value?.has(key(row))) ?? [])
  const all = computed(() => chosen.value.length > 0 && chosen.value.length === rows()!.length)

  function toggle(row: T) {
    const next = new Set(picked.value)
    if (!next.delete(key(row))) next.add(key(row))
    picked.value = next
  }
  const toggleAll = () => { picked.value = new Set(all.value ? [] : rows()?.map(key)) }
  const start = () => { picked.value = new Set() }
  const stop = () => { picked.value = undefined }
  return { picked, chosen, all, toggle, toggleAll, start, stop }
}
