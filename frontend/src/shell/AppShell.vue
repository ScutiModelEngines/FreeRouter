<script setup lang="ts">
import {computed, nextTick, onBeforeUnmount, onMounted, ref, watch} from "vue"
import {useRoute} from "vue-router"
import Icon from "../ui/Icon.vue"

const props = defineProps<{crumb?: string}>()
const emit = defineEmits<{signOut: []}>()

const NAV = [
  {to: "/dashboard", label: "Dashboard", icon: "dashboard"},
  {to: "/models", label: "Models", icon: "models"},
  {to: "/benchmark", label: "Benchmark", icon: "benchmark"},
  {to: "/sessions", label: "Sessions", icon: "clock"},
  {to: "/connections", label: "Connections", icon: "connections"},
  {to: "/keys", label: "Keys", icon: "keys"},
] as const

const route = useRoute()
const collapsed = ref(localStorage.getItem("freerouter.sidebar") === "collapsed")
const rail = ref<HTMLElement>()
const mark = ref<HTMLElement>()
const tip = ref<{text: string; top: number} | null>(null)
let observer: ResizeObserver | undefined

function isActive(to: string) {
  return route.path === to || route.path.startsWith(to + "/")
}

const crumbs = computed(() => {
  const metaTitle = typeof route.meta?.title === "string" ? route.meta.title : ""
  if (props.crumb) return [{label: "Dashboard"}, {label: props.crumb}]
  const item = NAV.find((entry) => isActive(entry.to))
  if (item && route.path !== item.to && metaTitle && metaTitle !== item.label) return [{label: item.label}, {label: metaTitle}]
  if (item) return [{label: item.label}]
  return metaTitle ? [{label: metaTitle}] : []
})

function toggle() {
  collapsed.value = !collapsed.value
  localStorage.setItem("freerouter.sidebar", collapsed.value ? "collapsed" : "expanded")
  tip.value = null
}

function placeMark() {
  const node = mark.value
  const active = rail.value?.querySelector<HTMLElement>('[aria-current="page"]')
  if (!node) return
  if (!active) {
    node.style.opacity = "0"
    return
  }
  const bar = rail.value!.getBoundingClientRect()
  const box = active.getBoundingClientRect()
  node.style.transform = `translateY(${box.top - bar.top + (box.height - 24) / 2}px)`
  node.style.opacity = "1"
}

function showTip(target: EventTarget | null, text: string) {
  const host = (target as HTMLElement | null)?.closest<HTMLElement>(".shell-nav")
  if (!collapsed.value || !host) return
  const box = host.getBoundingClientRect()
  tip.value = {text, top: box.top + box.height / 2}
}
function hideTip() { tip.value = null }

watch(() => route.path, () => { tip.value = null; void nextTick(placeMark) })
watch(collapsed, () => void nextTick(placeMark))
onMounted(() => {
  void nextTick(placeMark)
  observer = new ResizeObserver(placeMark)
  if (rail.value) observer.observe(rail.value)
  window.addEventListener("resize", placeMark)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  window.removeEventListener("resize", placeMark)
})
</script>

<template>
  <div class="shell" :class="{collapsed}">
    <header class="shell-head">
      <button class="shell-toggle" type="button" :aria-label="collapsed ? 'Expand sidebar' : 'Collapse sidebar'" :aria-expanded="!collapsed" @click="toggle">
        <Icon name="sidebar" />
      </button>
      <RouterLink to="/dashboard" class="shell-title" aria-label="FreeRouter dashboard">FreeRouter</RouterLink>
      <ol class="shell-crumbs" aria-label="Breadcrumb">
        <li v-for="item in crumbs" :key="item.label">{{ item.label }}</li>
      </ol>
    </header>

    <div class="shell-body">
      <nav ref="rail" class="shell-rail" aria-label="Main">
        <span ref="mark" class="shell-mark" aria-hidden="true" />
        <RouterLink v-for="item in NAV" :key="item.to" :to="item.to" class="shell-nav"
          :aria-current="isActive(item.to) ? 'page' : undefined"
          @mouseenter="showTip($event.currentTarget, item.label)" @mouseleave="hideTip" @focus="showTip($event.currentTarget, item.label)" @blur="hideTip">
          <Icon :name="item.icon" />
          <span>{{ item.label }}</span>
        </RouterLink>
        <div class="grow" />
        <button class="shell-nav" type="button"
          @mouseenter="showTip($event.currentTarget, 'Sign out')" @mouseleave="hideTip" @focus="showTip($event.currentTarget, 'Sign out')" @blur="hideTip"
          @click="emit('signOut')">
          <Icon name="logout" />
          <span>Sign out</span>
        </button>
      </nav>

      <main class="shell-main">
        <header class="shell-mhead">
          <RouterLink to="/dashboard" class="shell-title" aria-label="FreeRouter dashboard">FreeRouter</RouterLink>
          <button class="icon-button" type="button" aria-label="Sign out" title="Sign out" @click="emit('signOut')">
            <Icon name="logout" />
          </button>
        </header>
        <div class="shell-view">
          <slot />
        </div>
      </main>
    </div>

    <nav class="shell-tabs" aria-label="Main">
      <RouterLink v-for="item in NAV" :key="item.to" :to="item.to" class="shell-tab"
        :aria-current="isActive(item.to) ? 'page' : undefined">
        <Icon :name="item.icon" />
        <span>{{ item.label }}</span>
      </RouterLink>
    </nav>

    <div v-if="tip" class="shell-tip" role="tooltip" :style="{top: tip.top + 'px', left: collapsed ? '64px' : undefined}">{{ tip.text }}</div>
  </div>
</template>
