import { onMounted, watch } from 'vue'
import type { Ref } from 'vue'

/** The strip needs a CSS position. */
export function useStrip(strip: Ref<HTMLElement | undefined>, current: () => unknown) {
  function show(behavior: ScrollBehavior) {
    const box = strip.value
    const open = box?.querySelector<HTMLElement>('[aria-current], [aria-selected=true]')
    if (box && open) box.scrollTo?.({ left: open.offsetLeft - (box.clientWidth - open.offsetWidth) / 2, behavior })
  }
  onMounted(() => show('instant'))
  watch(current, () => show('smooth'), { flush: 'post' })
}
