/** Sets `--keyboard` to the height that the on-screen keyboard covers, so sheets stay above it.
 * Only Safari on iOS needs it: other browsers shrink the page (`interactive-widget` in index.html). */
export function trackKeyboard() {
  const view = globalThis.visualViewport
  if (!view) return
  const update = () => {
    // A zoomed page also has a small viewport.
    const covered = view.scale > 1.01 ? 0 : Math.max(0, Math.round(innerHeight - view.height - view.offsetTop))
    document.documentElement.style.setProperty('--keyboard', `${covered}px`)
  }
  view.addEventListener('resize', update)
  view.addEventListener('scroll', update)
}
