<script setup lang="ts">
import { computed, nextTick, ref, useId } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../ui/Icon.vue'
import MenuPopover from '../ui/MenuPopover.vue'

export interface KindItem { id: string; label: string; text: string; dot: string }

const props = defineProps<{ kinds: KindItem[]; current: string }>()
const router = useRouter()
const id = useId()
const menu = ref<InstanceType<typeof MenuPopover>>()
const button = ref<HTMLButtonElement>()
const now = computed(() => props.kinds.find((kind) => kind.id === props.current) ?? props.kinds[0])

async function open(kind: string) {
  menu.value?.close()
  await router.push(`/playground/${kind}`)
  await nextTick()
  document.querySelector<HTMLElement>('.play-kind')?.focus() // each kind has its own button
}
</script>

<template>
  <button ref="button" class="play-pick play-kind" type="button" :popovertarget="id" :aria-label="`Kind: ${now.label}`">
    <Icon :name="`m-${now.id}`" /><span>{{ now.label }}</span><Icon name="down" />
  </button>
  <MenuPopover :id="id" ref="menu" :anchor="button" aria-label="What to try" class="play-menu">
    <button v-for="kind in kinds" :key="kind.id" class="kind" type="button" :aria-pressed="kind.id === now.id" @click="open(kind.id)">
      <Icon :name="`m-${kind.id}`" /><span>{{ kind.label }}</span>
      <span v-if="kind.dot !== 'ok'" class="small muted">{{ kind.text }}</span>
    </button>
  </MenuPopover>
</template>

<style scoped>
.play-menu { --menu-max: min(420px, 75vh); }
.play-kind { flex: none; color: var(--text); font-weight: 600; }
.kind { display: flex; align-items: center; gap: 8px; }
.kind > span:first-of-type { flex: 1; text-align: start; }
.kind > .small { font-weight: 400; }
</style>
