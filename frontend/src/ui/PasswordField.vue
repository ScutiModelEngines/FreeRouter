<script setup lang="ts">
import { ref } from 'vue'
import Icon from './Icon.vue'

defineOptions({ inheritAttrs: false })
const value = defineModel<string>({ required: true })
const shown = defineModel<boolean>('shown', { default: false })
defineProps<{ secret?: string }>()

const input = ref<HTMLInputElement>()
defineExpose({ focus: () => input.value?.focus() })
</script>

<template>
  <span class="password-field">
    <input v-bind="$attrs" ref="input" v-model="value" :type="shown ? 'text' : 'password'" spellcheck="false" autocapitalize="off">
    <button class="icon-button" type="button" :aria-label="`${shown ? 'Hide' : 'Show'} ${secret || 'password'}`"
      :title="`${shown ? 'Hide' : 'Show'} ${secret || 'password'}`" @click="shown = !shown">
      <Icon :name="shown ? 'eye-off' : 'eye'" />
    </button>
  </span>
</template>

<style scoped>
.password-field { position: relative; display: block; flex: 1; min-width: 0; width: 100%; }
.password-field > input[type] { width: 100%; padding-inline-end: 40px; }
.password-field > .icon-button { position: absolute; inset-block: 0; inset-inline-end: 4px; width: 28px; height: 28px; margin-block: auto; }
.password-field > .icon-button::before { content: ""; position: absolute; inset: -8px -4px; }
@media (max-width: 767px) { .password-field > .icon-button::before { inset: -9px -5px -9px -13px; } }
</style>
