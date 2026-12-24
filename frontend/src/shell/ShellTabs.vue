<script setup lang="ts">
import {ref, watch} from "vue"
import {useRoute} from "vue-router"
import {HOME} from "../app.config"
import Icon from "../ui/Icon.vue"
import {MORE} from "./phone"
import {isActive} from "./useNavPlace"

defineProps<{items: {to: string; label: string; icon: string}[]; tab: number; path: string}>()

const route = useRoute()
const beforeMore = ref(HOME)
watch(() => route.fullPath, (_, old) => { if (isActive(MORE, route.path)) beforeMore.value = old })
</script>

<template>
  <nav class="shell-tabs" :class="{selected: tab >= 0}" :style="{'--tab': Math.max(tab, 0), '--tabs': items.length + 1}" aria-label="Main">
    <RouterLink v-for="item in items" :key="item.to" :to="item.to" class="shell-tab"
      :aria-current="isActive(item.to, path) ? 'page' : undefined">
      <Icon :name="item.icon" />
      <span>{{ item.label }}</span>
    </RouterLink>
    <RouterLink :to="isActive(MORE, route.path) ? beforeMore : MORE" class="shell-tab" :aria-current="tab === items.length ? 'page' : undefined">
      <Icon name="more" />
      <span>More</span>
    </RouterLink>
  </nav>
</template>
