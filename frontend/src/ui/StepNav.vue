<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink } from 'vue-router'
import Icon from './Icon.vue'
import { useSlidingHover } from './useSlidingHover'
import { useStrip } from './useStrip'

const props = withDefaults(defineProps<{
  label: string
  current: string
  steps: { id: string; label: string; icon?: string; to: string; disabled?: boolean }[]
  show?: 'auto' | 'label' | 'icon' | 'both'
  iconSide?: 'left' | 'right'
}>(), { show: 'auto', iconSide: 'left' })
const strip = ref<HTMLElement>()
useStrip(strip, () => props.current)
const { bar, enter } = useSlidingHover()
</script>

<template>
  <nav ref="strip" class="steps" v-bind="bar" :aria-label="label" :data-show="show" :data-icon-side="iconSide">
    <!-- A link without an address cannot be followed. -->
    <component :is="step.disabled ? 'a' : RouterLink" v-for="step in steps" :key="step.id" v-bind="step.disabled ? { role: 'link', 'aria-disabled': true } : { to: step.to }"
      :title="step.label" :aria-current="current === step.id ? 'page' : undefined" @pointerenter="enter">
      <Icon v-if="step.icon" :name="step.icon" /><span>{{ step.label }}</span>
    </component>
  </nav>
</template>
