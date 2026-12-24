<script setup lang="ts">
import {onBeforeUnmount, watchEffect} from "vue"
import {phoneHead} from "./phone"

const props = defineProps<{title?: string; back?: string}>()

watchEffect(() => { Object.assign(phoneHead, {title: props.title, back: props.back}) })
onBeforeUnmount(() => { Object.assign(phoneHead, {title: undefined, back: undefined}) })
</script>

<template>
  <Teleport v-if="phoneHead.actions" :to="phoneHead.actions"><slot /></Teleport>
</template>
