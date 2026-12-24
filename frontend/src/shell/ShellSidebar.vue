<script setup lang="ts">
import {ref, watch} from "vue"
import {useRoute} from "vue-router"
import type {NAV} from "../app.config"
import Icon from "../ui/Icon.vue"
import {dark, swapTheme, themeLabel} from "../ui/theme"
import type {NavOrder} from "./useNavOrder"
import {isActive} from "./useNavPlace"

const props = defineProps<{order: NavOrder<typeof NAV[number]>; activeIndex: number; path: string; collapsed: boolean; leaving?: boolean}>()
const emit = defineEmits<{signOut: []}>()

const route = useRoute()
const {items, drag, place, shift, down, track, up, cancel, click, key} = props.order
const tip = ref<{text: string; top: number} | null>(null)

function showTip(target: EventTarget | null, text: string) {
  const host = (target as HTMLElement | null)?.closest<HTMLElement>(".shell-nav")
  if (!props.collapsed || !host || drag.value) return
  const box = host.getBoundingClientRect()
  tip.value = {text, top: box.top + box.height / 2}
}
function hideTip() { tip.value = null }

function swap() {
  swapTheme()
  if (tip.value) tip.value.text = themeLabel.value
}

watch([() => route.path, () => !drag.value, () => props.collapsed], hideTip)
</script>

<template>
  <nav class="shell-rail" :class="{selected: activeIndex >= 0, dragging: drag, 'dragging-page': drag?.from === activeIndex}"
    :style="{'--at': place(Math.max(activeIndex, 0))}" aria-label="Main">
    <RouterLink v-for="(item, index) in items" :key="item.to" :to="item.to" class="shell-nav" :class="{held: drag?.from === index}" :style="shift(index)"
      draggable="false" aria-keyshortcuts="Alt+ArrowUp Alt+ArrowDown"
      @pointerdown="down($event, index)" @pointermove="track" @pointerup="up" @pointercancel="cancel" @click.capture="click" @keydown="key($event, index)"
      :aria-current="isActive(item.to, path) ? 'page' : undefined"
      @mouseenter="showTip($event.currentTarget, item.label)" @mouseleave="hideTip" @focus="showTip($event.currentTarget, item.label)" @blur="hideTip">
      <Icon :name="item.icon" />
      <span>{{ item.label }}</span>
    </RouterLink>
    <div class="grow" />
    <button class="shell-nav" type="button" @click="swap"
      @mouseenter="showTip($event.currentTarget, themeLabel)" @mouseleave="hideTip" @focus="showTip($event.currentTarget, themeLabel)" @blur="hideTip">
      <Icon :name="dark ? 'sun' : 'moon'" />
      <span>{{ themeLabel }}</span>
    </button>
    <button class="shell-nav" type="button"
      @mouseenter="showTip($event.currentTarget, 'Sign out')" @mouseleave="hideTip" @focus="showTip($event.currentTarget, 'Sign out')" @blur="hideTip"
      :aria-disabled="leaving || undefined" @click="emit('signOut')">
      <span v-if="leaving" class="spinner" /><Icon v-else name="logout" />
      <span>Sign out</span>
    </button>
  </nav>
  <div v-if="tip" class="shell-tip" role="tooltip" :style="{top: tip.top + 'px', left: '64px'}">{{ tip.text }}</div>
</template>
