let tip: HTMLDivElement | null
let leaving: ReturnType<typeof setTimeout> | undefined

export function showTip(button: HTMLElement, text: string) {
  clearTimeout(leaving)
  if (!tip) {
    tip = document.createElement("div")
    tip.className = "copy-tip"
    tip.setAttribute("popover", "manual")
    tip.setAttribute("role", "status")
    document.body.append(tip)
  }
  tip.hidePopover?.()
  tip.textContent = text
  delete tip.dataset.placed
  tip.showPopover()
  const anchor = button.getBoundingClientRect(), box = tip.getBoundingClientRect()
  const above = anchor.top - box.height - 6
  tip.style.left = Math.max(4, Math.min(anchor.left + anchor.width / 2 - box.width / 2, innerWidth - box.width - 4)) + "px"
  tip.style.top = (above >= 4 ? above : anchor.bottom + 6) + "px"
  tip.dataset.placed = ""
}

export function hideTip() {
  clearTimeout(leaving)
  tip?.hidePopover?.()
}

/** For `pointerleave`: a finger covers the tip while it presses, so the tip stays a moment longer. */
export function leaveTip(event: PointerEvent) {
  if (event.pointerType === "touch") leaving = setTimeout(hideTip, 1500)
  else hideTip()
}
