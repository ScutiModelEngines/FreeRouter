<script setup lang="ts">
import { computed, useId } from 'vue'
import AppDialog from './AppDialog.vue'
import type { RowAction } from './columns'
import Icon from './Icon.vue'

/** Everything about one row. The slot holds `<dt>` and `<dd>` pairs. */
const props = defineProps<{ title: string; note?: string; actions?: RowAction[] }>()
const open = defineModel<boolean>('open', { required: true })
const id = useId()
const main = computed(() => props.actions?.filter((action) => action.primary) ?? [])

/** An action that shows its progress with `press()` keeps the dialog open until it ends. */
async function run(action: RowAction, button: HTMLElement) {
  const work = action.run(button)
  if (button.dataset.pressing !== undefined) await work
  open.value = false
}
</script>

<template>
  <AppDialog v-model:open="open" :labelledby="id">
    <div class="row title-row">
      <h2 :id="id" class="grow">{{ title }}</h2>
      <button class="icon-button modal-close" type="button" data-close aria-label="Close" title="Close" :autofocus="!main.length" @click="open = false"><Icon name="close" /></button>
    </div>
    <p v-if="note" class="muted small">{{ note }}</p>
    <dl class="facts"><slot /></dl>
    <div v-if="main.length" class="dialog-actions">
      <button v-for="(action, index) in main" :key="action.id" :class="index === main.length - 1 ? 'primary' : 'secondary'" type="button" :autofocus="index === main.length - 1" :disabled="action.disabled" :title="action.hint" @click="run(action, $event.currentTarget as HTMLElement)">{{ action.label }}</button>
    </div>
  </AppDialog>
</template>

<style scoped>
.title-row { flex-wrap: nowrap; align-items: flex-start; }
h2 { min-width: 0; margin: 6px 0 0; overflow-wrap: anywhere; }
p { overflow-wrap: anywhere; }
.facts { gap: 10px 16px; margin-block-start: 16px; }
</style>
