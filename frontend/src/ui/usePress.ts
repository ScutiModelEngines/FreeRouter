import {hideTip, showTip} from "./tip"

export const HOLD_MS = 1000
const LOADING_AFTER_MS = 100

let live: HTMLElement | undefined
/** A modal dialog makes everything outside it inert, so the text goes inside. */
function announce(near: HTMLElement, text: string) {
  if (!live) {
    live = document.createElement("div")
    live.className = "sr-only"
    live.style.top = "0"
    live.setAttribute("role", "status")
  }
  const home = near.closest("dialog") ?? document.body
  if (live.parentElement !== home) home.append(live)
  live.textContent = ""
  setTimeout(() => { live!.textContent = text }, 50)
}

export function pressOnly(button: HTMLElement) {
  button.dataset.pressed = ""
  button.addEventListener("animationend", () => delete button.dataset.pressed, {once: true})
}

export interface PressOptions {
  /** Shows loading at once. Without it, loading shows when the work takes longer than a moment. */
  lazy?: boolean
  done?: string
  fail?: string
  loading?: string
  tip?: string
  failTip?: string
  label?: HTMLElement
}

export interface PressResult {
  ok: boolean
  value?: unknown
  error?: unknown
}

export async function press(button: HTMLElement, work: () => unknown, options: PressOptions = {}): Promise<PressResult | null> {
  if (button.dataset.pressing !== undefined) return null
  const {lazy = false, done, fail, loading, tip: doneTip, failTip, label} = options
  const isIcon = button.classList.contains("icon-button")
  const box = button.getBoundingClientRect()
  button.dataset.pressing = ""
  button.setAttribute("aria-disabled", "true")
  button.style.width = box.width + "px"
  button.style.height = box.height + "px"
  const use = isIcon ? button.querySelector("use") : null
  const holder = isIcon ? null : label ?? button
  const original = isIcon ? use?.getAttribute("href") : holder?.textContent
  const showLoading = () => {
    if (isIcon) {
      const spin = document.createElement("span")
      spin.className = "spinner press-spinner"
      button.append(spin)
      button.dataset.loading = ""
    } else if (holder) {
      holder.textContent = loading ?? original ?? ""
      holder.dataset.dots = ""
    }
  }
  const timer = lazy ? showLoading() : setTimeout(showLoading, LOADING_AFTER_MS)
  let ok = true, value: unknown, error: unknown
  try { value = await work(); } catch (caught) { ok = false; error = caught }
  clearTimeout(timer || undefined)
  // The work took the button away, for example with a page change: nothing is left to restore.
  if (!button.isConnected) return {ok, value, error}
  button.querySelector(".press-spinner")?.remove()
  delete button.dataset.loading
  if (holder) delete holder.dataset.dots
  const state = ok ? "done" : "failed"
  let result = ""
  button.dataset[state] = ""
  if (isIcon) {
    use?.setAttribute("href", "#i-" + (ok ? (done ?? "check") : (fail ?? "close")))
    showTip(button, ok ? doneTip ?? "Done" : failTip ?? (error instanceof Error ? error.message : "Failed"))
  } else if (holder) {
    result = holder.textContent = ok ? done ?? "Done" : fail ?? "Failed"
    announce(button, result)
  }
  setTimeout(() => {
    delete button.dataset[state]
    delete button.dataset.pressing
    button.removeAttribute("aria-disabled")
    button.style.width = button.style.height = ""
    if (isIcon) { use?.setAttribute("href", original ?? ""); hideTip() }
    else if (holder?.textContent === result) holder.textContent = original ?? ""
  }, HOLD_MS)
  return {ok, value, error}
}
