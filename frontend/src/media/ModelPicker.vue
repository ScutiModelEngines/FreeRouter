<script setup lang="ts">
import { computed, nextTick, ref, useId } from 'vue'
import type { FreeModel } from '../api/api'
import Icon from '../ui/Icon.vue'
import MenuPopover from '../ui/MenuPopover.vue'
import { narrow } from '../ui/narrow'

const model = defineModel<string>({ required: true })
const props = defineProps<{ groups: { label: string; models: FreeModel[] }[]; /** Shown while there is nothing to choose. */ missing: string }>()

const id = useId()
const button = ref<HTMLButtonElement>()
const menu = ref<InstanceType<typeof MenuPopover>>()
const field = ref<HTMLInputElement>()
const list = ref<HTMLElement>()
const search = ref('')
const loaded = ref(false) // hundreds of rows, so they wait for the first press
const expanded = ref(false)
const chosen = computed(() => props.groups.flatMap((group) => group.models).find((item) => item.id === model.value))
const found = computed(() => {
  const words = search.value.toLowerCase().split(/\s+/).filter(Boolean)
  return props.groups
    .map((group) => ({ ...group, models: group.models.filter((item) => words.every((word) => item.label.toLowerCase().includes(word))) }))
    .filter((group) => group.models.length)
})

function toggled(open: boolean) {
  expanded.value = open
  if (!open) search.value = ''
  else {
    list.value?.querySelector('[aria-pressed=true]')?.scrollIntoView?.({ block: 'center' })
    if (!narrow.value) field.value?.focus({ preventScroll: true }) // on a phone the keyboard would cover the list
  }
}
async function openByKey() {
  loaded.value = true
  await nextTick()
  menu.value?.open(button.value)
}
function choose(value?: string) {
  if (!value) return
  model.value = value
  menu.value?.close()
  button.value?.focus()
}
</script>

<template>
  <button ref="button" class="play-pick model-pick" type="button" :disabled="!groups.length" :popovertarget="id" :aria-expanded="expanded"
    :aria-label="`Model: ${chosen?.label ?? missing}`" @click="loaded = true" @keydown.down.prevent="openByKey">
    <span>{{ chosen?.label ?? missing }}</span><Icon name="down" />
  </button>
  <MenuPopover :id="id" ref="menu" :anchor="button" aria-label="Model" class="model-menu" @toggle="toggled">
    <div v-if="loaded" ref="list">
      <div class="find">
        <input ref="field" v-model="search" type="search" aria-label="Search models" placeholder="Search models" autocomplete="off" spellcheck="false"
          @keydown.enter.prevent="choose(found[0]?.models[0].id)" @keydown.home.stop @keydown.end.stop>
      </div>
      <div v-for="group in found" :key="group.label" role="group" :aria-label="group.label">
        <p class="heading small muted" aria-hidden="true">{{ group.label }}</p>
        <button v-for="item in group.models" :key="item.id" type="button" :aria-pressed="item.id === model" @click="choose(item.id)">{{ item.label }}</button>
      </div>
      <p v-if="!found.length" class="heading small muted" role="status">No models match this search.</p>
    </div>
  </MenuPopover>
</template>

<style scoped>
.model-pick { max-width: 260px; }
.model-menu { --menu-max: min(440px, 70vh); width: 320px; }
/* A fixed height, so the menu does not jump while a search shortens the list. */
.model-menu :deep(.menu-body) { height: calc(var(--menu-max) - 10px); }
/* The top fade would dim the search field, which stays there. */
.model-menu :deep(.menu-body[data-fade-top]) { mask-image: none; }
.find { position: sticky; top: 0; z-index: 2; padding-block-end: 4px; background: var(--float); }
.find input { width: 100%; padding: 8px 12px; }
.heading { margin: 0; padding: 10px 12px 4px; font-weight: 600; }
@media (max-width: 767px) {
  .model-menu { width: 100vw; }
  .model-menu :deep(.menu-body) { height: 75vh; }
  .find { top: -12px; padding-block: 4px 8px; }
  .find input { min-height: 48px; font-size: 16px; }
}
</style>
