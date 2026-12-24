import {computed} from "vue"
import type {Ref} from "vue"
import {useRoute} from "vue-router"
import {BAR_PAGES, MORE} from "./phone"

export const isActive = (to: string, path: string) => path === to || path.startsWith(to + "/")

export function useNavPlace<T extends {to: string}>(items: Readonly<Ref<T[]>>) {
  const route = useRoute()
  const activeIndex = computed(() => items.value.findIndex((entry) => isActive(entry.to, route.path)))
  const barItems = computed(() => items.value.slice(0, BAR_PAGES))

  // From left to right: the bottom bar, More, the pages on it, the pages inside those.
  function placeOf(path: string) {
    const more = barItems.value.length
    if (isActive(MORE, path)) return more
    const index = items.value.findIndex((entry) => isActive(entry.to, path))
    return index < more ? index : more + path.slice(items.value[index]!.to.length).split("/").length
  }
  const tab = computed(() => Math.min(placeOf(route.path), barItems.value.length))

  return {activeIndex, barItems, placeOf, tab}
}
