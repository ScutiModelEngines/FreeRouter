const TEXT = 'textarea, input:not([type=checkbox], [type=radio], [type=range], [type=file], [type=button]), [contenteditable]'
/** A smaller change is the browser's address bar, not a keyboard. */
const KEYBOARD = 120

/** Keeps the page inside what the on-screen keyboard leaves free, with the focused field in sight.
 * `--view-height` and `--view-top`: the part of the page that shows while a text field has the focus.
 * `--keyboard`: what the keyboard covers of the screen, for sheets. `data-keyboard`: it is open.
 * Safari on iOS lays the keyboard over the page and moves the page; other browsers shrink the page (`interactive-widget` in index.html). */
export function trackKeyboard() {
  const view = globalThis.visualViewport
  if (!view) return
  const root = document.documentElement
  let width = 0
  let full = 0
  let last = 0

  const update = () => {
    const focused = document.activeElement
    const zoomed = view.scale > 1.01 // a zoomed page also has a small viewport
    const typing = !zoomed && !!focused?.matches(TEXT)
    if (view.width !== width) { width = view.width; full = 0 }
    if (!zoomed) full = Math.max(full, view.height)
    const open = typing && full - view.height > KEYBOARD

    root.style.setProperty('--keyboard', `${zoomed ? 0 : Math.max(0, Math.round(innerHeight - view.height - view.offsetTop))}px`)
    if (typing) {
      root.style.setProperty('--view-height', `${view.height}px`)
      root.style.setProperty('--view-top', `${view.pageTop}px`)
    } else {
      root.style.removeProperty('--view-height')
      root.style.removeProperty('--view-top')
    }
    root.toggleAttribute('data-keyboard', open)
    if (open && view.height !== last) requestAnimationFrame(() => focused?.scrollIntoView({ block: 'nearest' }))
    last = open ? view.height : 0
  }

  view.addEventListener('resize', update)
  view.addEventListener('scroll', update)
  addEventListener('focusin', update)
  addEventListener('focusout', () => setTimeout(update)) // after the next field has the focus
  update()
}
