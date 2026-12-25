<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { useSlidingHover } from './useSlidingHover'
import { useStrip } from './useStrip'

/** `panel` is the id of the element the tabs change. A tab's own id is that id, a dash and the tab's id. */
const props = withDefaults(defineProps<{
  label: string
  panel: string
  tabs: { id: string; label: string; icon?: string; disabled?: boolean }[]
  show?: 'auto' | 'label' | 'icon' | 'both'
  iconSide?: 'left' | 'right'
}>(), { show: 'auto', iconSide: 'left' })
const current = defineModel<string>({ required: true })
const list = ref<HTMLElement>()
useStrip(list, () => current.value)
const { bar, enter } = useSlidingHover()

const enabled = computed(() => props.tabs.filter((tab) => !tab.disabled))
// Tab must reach the list even when the open tab is disabled.
const stop = computed(() => (enabled.value.find((tab) => tab.id === current.value) ?? enabled.value[0])?.id)

const STEP: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1 }
function move(event: KeyboardEvent) {
  const last = enabled.value.length - 1
  const at = enabled.value.findIndex((tab) => tab.id === stop.value)
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? last : event.key in STEP ? (at + STEP[event.key] + last + 1) % (last + 1) : -1
  if (next < 0) return
  event.preventDefault()
  current.value = enabled.value[next].id
  list.value?.querySelectorAll<HTMLElement>('[role=tab]:not(:disabled)')[next].focus()
}
</script>

<template>
  <div ref="list" class="steps" v-bind="bar" role="tablist" :aria-label="label" :data-show="show" :data-icon-side="iconSide" @keydown="move">
    <button v-for="tab in tabs" :id="`${panel}-${tab.id}`" :key="tab.id" type="button" role="tab" :disabled="tab.disabled" :title="tab.icon && tab.label" :aria-selected="tab.id === current"
      :aria-controls="panel" :tabindex="tab.id === stop ? 0 : -1" @click="current = tab.id" @pointerenter="enter"><Icon v-if="tab.icon" :name="tab.icon" /><span>{{ tab.label }}</span></button>
  </div>
</template>
