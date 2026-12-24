import {nextTick, onBeforeUnmount} from "vue"
import type {Ref} from "vue"
import {useRouter} from "vue-router"
import {narrow} from "../ui/narrow"

/** Lets the browser start the animations of a press before the next page keeps it busy. A hidden window draws no frames. */
const started = () => new Promise<void>((done) => {
  requestAnimationFrame(() => setTimeout(done))
  setTimeout(done, 50)
})

/** Another page opens in three steps: the press shows at once, the page is built, the page slides in.
 * Building it inside a view transition would freeze the whole screen until it is ready.
 * `placeOf` gives the place of a path from left to right, -1 when it has none. */
export function usePageSlide(view: Ref<HTMLElement | undefined>, pressed: Ref<string | undefined>, placeOf: (path: string) => number) {
  const router = useRouter()
  let side = 0
  let leaving: Animation | undefined

  const stops = [
    router.beforeEach((to, from) => { if (to.matched[0] !== from.matched[0]) pressed.value = to.path }),
    router.beforeResolve((to, from) => {
      if (to.matched[0] === from.matched[0]) return
      const at = placeOf(to.path), was = placeOf(from.path)
      side = narrow.value && at >= 0 && was >= 0 ? Math.sign(at - was) : 0
      if (side) leaving = view.value?.animate({opacity: 0, transform: `translateX(${side * -32}px)`}, {duration: 90, easing: "ease-in", fill: "forwards"})
      return started()
    }),
    router.afterEach(async (_to, _from, failure) => {
      const from = side, old = leaving
      side = 0
      leaving = pressed.value = undefined
      if (!failure && from) {
        await nextTick()
        view.value?.animate([{opacity: 0, transform: `translateX(${from * 48}px)`}, {opacity: 1, transform: "none"}], {duration: 240, easing: "cubic-bezier(.2, .8, .2, 1)"})
      }
      old?.cancel()
    }),
    router.onError(() => { pressed.value = undefined }),
  ]
  onBeforeUnmount(() => stops.forEach((stop) => stop()))
}
