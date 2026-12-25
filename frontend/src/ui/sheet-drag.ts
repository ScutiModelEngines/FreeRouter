import { narrow } from './narrow'

/** On phones a sheet follows a drag on its top. A long or fast pull closes it. dialogs.css stops scrolling on the same parts. */
const TOP = '.sheet-grab, .menu-title, dialog > h2, dialog > form > h2, dialog > div:not(.dialog-body):has(> h2, > div > h2)'
const FAR = 120
const FAST = 0.5 // px per ms

function shut(sheet: HTMLElement): boolean {
  if (sheet instanceof HTMLDialogElement) {
    // The same way as Escape, so a dialog that must stay open stays open.
    sheet.dispatchEvent(new Event('cancel', { cancelable: true }))
    return !sheet.open
  }
  sheet.closest<HTMLElement>('[popover]')?.hidePopover()
  return true
}

async function release(sheet: HTMLElement, pull: boolean) {
  const from = sheet.style.transform
  // The closing animation starts where the finger left the sheet.
  if (pull && shut(sheet)) await Promise.allSettled((sheet.getAnimations?.() ?? []).map((animation) => animation.finished))
  else sheet.animate?.([{ transform: from }, { transform: 'none' }], { duration: 220, easing: 'cubic-bezier(.2, .8, .2, 1)' })
  sheet.style.transform = ''
}

function onDown(event: PointerEvent) {
  if (!narrow.value || event.button || !(event.target instanceof Element) || event.target.closest('button, a, input, select, textarea')) return
  const top = event.target.closest<HTMLElement>(TOP)
  const sheet = top?.closest<HTMLElement>('.menu-body, dialog:not([data-side=left], [data-side=right])')
  if (!top || !sheet) return

  const { pointerId, clientY: start } = event
  const drag = new AbortController()
  let way = 0, speed = 0, last = event
  top.setPointerCapture?.(pointerId)
  const move = (next: PointerEvent) => {
    if (next.pointerId !== pointerId) return
    speed = (next.clientY - last.clientY) / Math.max(1, next.timeStamp - last.timeStamp)
    last = next
    way = Math.max(0, next.clientY - start)
    sheet.style.transform = `translateY(${way}px)`
  }
  const end = (next: PointerEvent) => {
    if (next.pointerId !== pointerId) return
    drag.abort()
    const held = next.timeStamp - last.timeStamp > 100
    if (way) void release(sheet, next.type === 'pointerup' && (way > Math.min(FAR, sheet.offsetHeight / 3) || (!held && speed > FAST)))
  }
  top.addEventListener('pointermove', move, { signal: drag.signal })
  top.addEventListener('pointerup', end, { signal: drag.signal })
  top.addEventListener('pointercancel', end, { signal: drag.signal })
}

export function trackSheetDrag() {
  document.addEventListener('pointerdown', onDown)
}
