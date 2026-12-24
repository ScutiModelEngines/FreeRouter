export interface Column<T> {
  id: string
  label: string
  text: (row: T) => string | number
  /** Least room in px. The first column, and one that grows, also share what is left. */
  width: number
  grow?: boolean
}

export interface RowAction {
  id: string
  label: string
  icon: string
  /** `button` is what the user pressed, for `press()`. */
  run: (button: HTMLElement) => unknown
  disabled?: boolean
  /** Tooltip, when it says more than the label. */
  hint?: string
  danger?: boolean
  /** Also a labelled button in the details dialog. */
  primary?: boolean
}

/** Columns stand in order of importance, so the last ones go first. Without a known room all stay. */
export function columnsThatFit<C extends { width: number }>(columns: C[], room: number): C[] {
  if (!room) return columns
  let used = 0
  const end = columns.findIndex((column) => (used += column.width) > room)
  return end < 0 ? columns : columns.slice(0, Math.max(1, end))
}

/** At most three icons, or two on phones; the rest goes behind the three dots. */
export function splitActions<A>(actions: A[], phone: boolean): { shown: A[]; more: A[] } {
  const most = phone ? 2 : 3
  const shown = actions.length <= most ? actions.length : phone ? 1 : 3
  return { shown: actions.slice(0, shown), more: actions.slice(shown) }
}
