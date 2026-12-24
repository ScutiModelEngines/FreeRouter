import {computed, ref} from "vue"
import type {Ref} from "vue"
import {useRoute} from "vue-router"
import {HOME} from "../app.config"
import {BAR_PAGES, MORE} from "./phone"

export const isActive = (to: string, path: string) => path === to || path.startsWith(to + "/")

export function useNavPlace<T extends {to: string}>(items: Readonly<Ref<T[]>>) {
  const route = useRoute()
  /** The page that is about to open. The menus show it at once, before the page is ready. */
  const pressed = ref<string>()
  const path = computed(() => pressed.value ?? route.path)
  const activeIndex = computed(() => items.value.findIndex((entry) => isActive(entry.to, route.path)))
  const pressedIndex = computed(() => items.value.findIndex((entry) => isActive(entry.to, path.value)))
  // The home page sits in the middle of the bar, wherever it is among the first pages.
  const barItems = computed(() => {
    const bar = items.value.slice(0, BAR_PAGES)
    const home = bar.findIndex((entry) => entry.to === HOME)
    if (home >= 0) bar.splice(BAR_PAGES / 2, 0, ...bar.splice(home, 1))
    return bar
  })

  // From left to right: the bottom bar, More, the pages on it, the pages inside those.
  function placeOf(path: string) {
    const more = barItems.value.length
    if (isActive(MORE, path)) return more
    const entry = items.value.find((entry) => isActive(entry.to, path))
    if (!entry) return -1
    const index = barItems.value.indexOf(entry)
    return index >= 0 ? index : more + path.slice(entry.to.length).split("/").length
  }
  const tab = computed(() => Math.min(placeOf(path.value), barItems.value.length))

  return {activeIndex, barItems, path, placeOf, pressed, pressedIndex, tab}
}
