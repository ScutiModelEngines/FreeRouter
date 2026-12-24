<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import type { RowAction } from './columns'
import { splitActions } from './columns'
import Icon from './Icon.vue'
import MenuPopover from './MenuPopover.vue'
import { narrow } from './narrow'

const props = defineProps<{ actions: RowAction[]; /** The row, for screen readers. */ name: string }>()
const id = useId()
const split = computed(() => splitActions(props.actions, narrow.value))
const dots = ref<HTMLButtonElement>()
const menu = ref<InstanceType<typeof MenuPopover>>()
const open = ref(false)

function choose(action: RowAction) {
  menu.value?.close()
  action.run(dots.value!)
}
</script>

<template>
  <span class="row-actions">
    <button v-for="action in split.shown" :key="action.id" class="icon-button" :class="{ error: action.danger }" type="button" :disabled="action.disabled"
      :aria-label="`${action.label}: ${name}`" :title="action.hint ?? action.label" @click="action.run($event.currentTarget as HTMLElement)"><Icon :name="action.icon" /></button>
    <template v-if="split.more.length">
      <button ref="dots" class="icon-button" type="button" :popovertarget="id" :aria-expanded="open" :aria-label="`More actions: ${name}`" title="More actions"><Icon name="more" /></button>
      <MenuPopover :id="id" ref="menu" :anchor="dots" aria-label="More actions" @toggle="open = $event">
        <button v-for="action in split.more" :key="action.id" type="button" :class="{ error: action.danger }" :disabled="action.disabled" :title="action.hint" @click="choose(action)"><Icon :name="action.icon" />{{ action.label }}</button>
      </MenuPopover>
    </template>
  </span>
</template>
