<script setup lang="ts">
import {computed, nextTick, onBeforeUnmount, onMounted, provide, ref, toRef, watch} from "vue"
import {loadRouteLocation, useRoute, useRouter} from "vue-router"
import {APP, HOME, NAV} from "../app.config"
import Icon from "../ui/Icon.vue"
import {narrow} from "../ui/narrow"
import {portrait} from "../ui/portrait"
import {BAR_PAGES, MORE, phoneHead, signOutKey} from "./phone"
import ShellSidebar from "./ShellSidebar.vue"
import ShellTabs from "./ShellTabs.vue"
import {useNavOrder} from "./useNavOrder"
import {useNavPlace} from "./useNavPlace"
import {usePageSlide} from "./usePageSlide"

const props = defineProps<{leaving?: boolean; crumb?: string}>()
const emit = defineEmits<{signOut: []}>()
provide(signOutKey, {leaving: toRef(props, "leaving"), signOut: () => emit("signOut")})

const route = useRoute()
const order = useNavOrder(NAV)
const {items} = order
const {activeIndex, barItems, path, placeOf, pressed, pressedIndex, tab} = useNavPlace(items)
const collapsed = ref(localStorage.getItem(`${APP.key}.sidebar`) === "collapsed")
const slim = computed(() => collapsed.value || portrait.value)

const view = ref<HTMLElement>()
usePageSlide(view, pressed, placeOf)

// Load the other pages early, so the first press on each one opens it at once.
const router = useRouter()
const early = setTimeout(() => { for (const {to} of [...items.value, {to: MORE}]) loadRouteLocation(router.resolve(to)).catch(() => {}) }, 1500)
onBeforeUnmount(() => clearTimeout(early))

const main = ref<HTMLElement>()
// Another page starts at its top; another view of the same page keeps its place.
watch(() => route.matched[0], () => { if (view.value) view.value.scrollTop = 0 }, {flush: "post"})
const title = computed(() => phoneHead.title ?? items.value[activeIndex.value]?.label ?? route.meta.title)
const back = computed(() => phoneHead.back ?? (activeIndex.value >= BAR_PAGES ? MORE : undefined))
const actions = ref<HTMLElement>()
onMounted(() => { phoneHead.actions = actions.value })
onBeforeUnmount(() => { phoneHead.actions = undefined })

const crumbs = computed(() => {
  const item = items.value[activeIndex.value]
  const inner = props.crumb ?? (item && route.path !== item.to ? route.meta.title : undefined)
  return [...new Set([item?.label ?? route.meta.title, inner])].filter(Boolean)
})

async function toggle() {
  const from = main.value!.getBoundingClientRect().left
  collapsed.value = !collapsed.value
  localStorage.setItem(`${APP.key}.sidebar`, collapsed.value ? "collapsed" : "expanded")
  await nextTick()
  const shift = from - main.value!.getBoundingClientRect().left
  main.value!.animate?.([{transform: `translateX(${shift}px)`}, {transform: "none"}], {duration: 300, easing: "cubic-bezier(.2, .8, .2, 1)"})
}
</script>

<template>
  <div class="shell" :class="{collapsed: slim}">
    <header class="shell-head">
      <button class="shell-toggle" type="button" :aria-label="collapsed ? 'Expand sidebar' : 'Collapse sidebar'" :aria-expanded="!collapsed" @click="toggle">
        <Icon name="sidebar" />
      </button>
      <RouterLink :to="HOME" class="shell-title">{{ APP.name }}</RouterLink>
      <ol class="crumbs shell-crumbs" aria-label="Breadcrumb">
        <li v-for="crumb in crumbs" :key="crumb">{{ crumb }}</li>
      </ol>
      <div v-if="!narrow" class="shell-tools"><slot name="tools" /></div>
    </header>

    <div class="shell-body">
      <ShellSidebar :order="order" :active-index="pressedIndex" :path="path" :collapsed="slim" :leaving="leaving" @sign-out="emit('signOut')" />

      <main ref="main" class="shell-main">
        <header class="shell-mhead">
          <RouterLink v-if="back" class="icon-button shell-back" :to="back" aria-label="Back" title="Back"><Icon name="chevron" /></RouterLink>
          <strong class="shell-page">{{ title }}</strong>
          <div class="shell-tools">
            <div ref="actions" class="shell-actions" />
            <slot v-if="narrow" name="tools" />
          </div>
        </header>
        <div ref="view" class="shell-view">
          <slot />
        </div>
      </main>
    </div>

    <ShellTabs :items="barItems" :tab="tab" :path="path" />
  </div>
</template>
