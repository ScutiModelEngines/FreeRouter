<script setup lang="ts">
import {computed, onBeforeUnmount, onMounted, provide, ref, toRef, watch} from "vue"
import {useRoute} from "vue-router"
import {APP, HOME, NAV} from "../app.config"
import Icon from "../ui/Icon.vue"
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
const {activeIndex, barItems, placeOf, tab} = useNavPlace(items)
const collapsed = ref(localStorage.getItem(`${APP.key}.sidebar`) === "collapsed")

usePageSlide(placeOf)

const view = ref<HTMLElement>()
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

function toggle() {
  collapsed.value = !collapsed.value
  localStorage.setItem(`${APP.key}.sidebar`, collapsed.value ? "collapsed" : "expanded")
}
</script>

<template>
  <div class="shell" :class="{collapsed}">
    <header class="shell-head">
      <button class="shell-toggle" type="button" :aria-label="collapsed ? 'Expand sidebar' : 'Collapse sidebar'" :aria-expanded="!collapsed" @click="toggle">
        <Icon name="sidebar" />
      </button>
      <RouterLink :to="HOME" class="shell-title">{{ APP.name }}</RouterLink>
      <ol class="crumbs shell-crumbs" aria-label="Breadcrumb">
        <li v-for="crumb in crumbs" :key="crumb">{{ crumb }}</li>
      </ol>
    </header>

    <div class="shell-body">
      <ShellSidebar :order="order" :active-index="activeIndex" :collapsed="collapsed" :leaving="leaving" @sign-out="emit('signOut')" />

      <main class="shell-main">
        <header class="shell-mhead">
          <RouterLink v-if="back" class="icon-button shell-back" :to="back" aria-label="Back" title="Back"><Icon name="chevron" /></RouterLink>
          <strong class="shell-page">{{ title }}</strong>
          <div ref="actions" class="shell-actions" />
        </header>
        <div ref="view" class="shell-view">
          <slot />
        </div>
      </main>
    </div>

    <ShellTabs :items="barItems" :tab="tab" />
  </div>
</template>
