import {nextTick, onBeforeUnmount} from "vue"
import {useRouter} from "vue-router"
import {narrow} from "../ui/narrow"

/** `placeOf` gives the place of a path from left to right, -1 when it has none. */
export function usePageSlide(placeOf: (path: string) => number) {
  const router = useRouter()
  const root = document.documentElement
  let current: ViewTransition | undefined

  onBeforeUnmount(router.beforeResolve((to, from) => {
    const at = placeOf(to.path), was = placeOf(from.path)
    if (to.matched[0] === from.matched[0]) return
    if (!narrow.value || !document.startViewTransition || at < 0 || was < 0 || at === was) return
    return new Promise<void>((proceed) => {
      root.dataset.slide = at > was ? "next" : "back"
      const slide = current = document.startViewTransition(() => new Promise<void>((drawn) => {
        const off = router.afterEach(async (ended) => {
          if (ended !== to) return
          off()
          await nextTick()
          drawn()
        })
        proceed()
      }))
      // Rejects when a newer slide takes over or the window is hidden. The page still opens.
      slide.ready.catch(() => {})
      void slide.finished.finally(() => { if (current === slide) delete root.dataset.slide })
    })
  }))
}
