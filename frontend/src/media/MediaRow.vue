<script setup lang="ts">
import { computed } from 'vue'
import type { MediaKind } from '../api/api'
import { millis, providerLabel, relative } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import { modelName, stateOf } from './state'

const props = defineProps<{ kind: MediaKind }>()
const emit = defineEmits<{ choose: []; test: [] }>()

const state = computed(() => stateOf(props.kind))
const last = computed(() => {
  const item = props.kind.last
  if (!item) return 'Not used since the last restart'
  return item.ok ? `Answered ${relative(item.at)} in ${millis(item.ms)}` : `Failed ${relative(item.at)}`
})
</script>

<template>
  <li class="media-row">
    <span class="badge" :class="state.dot"><Icon :name="`m-${kind.id}`" /></span>
    <div class="what">
      <h3>{{ kind.label }}</h3>
      <code class="small muted">{{ kind.path }}</code>
    </div>
    <div class="who">
      <p class="name" :title="kind.current?.model_id">{{ kind.current ? modelName(kind.current) : 'No model' }}</p>
      <p class="small muted">{{ kind.current ? `${providerLabel(kind.current.router)} · ${kind.chosen ? 'chosen' : 'automatic'}` : `${kind.options} to choose from` }}</p>
    </div>
    <div class="how">
      <p class="state"><span class="dot" :class="state.dot" aria-hidden="true" />{{ state.text }}</p>
      <p class="small muted" :title="kind.last?.message ?? undefined">{{ last }}</p>
    </div>
    <div class="actions">
      <button class="icon-button" type="button" aria-haspopup="dialog" :disabled="!kind.current" :aria-label="`Test ${kind.label}`" title="Test" @click="emit('test')"><Icon name="pulse" /></button>
      <button class="icon-button" type="button" aria-haspopup="dialog" :disabled="!kind.options" :aria-label="`Choose the ${kind.label} model`" title="Choose model" @click="emit('choose')"><Icon name="edit" /></button>
    </div>
  </li>
</template>

<style scoped>
.media-row { display: grid; grid-template-columns: 40px minmax(0, 1.2fr) minmax(0, 1.3fr) minmax(0, 1.3fr) auto; align-items: center; gap: 4px 16px; min-height: 68px; padding: 10px 16px; border-top: 1px solid var(--line); }
.media-row:first-child { border-top: 0; }
.badge { display: grid; place-items: center; width: 40px; height: 40px; border-radius: var(--radius); background: var(--hover); color: var(--muted); }
.badge.ok { background: color-mix(in srgb, var(--positive) 14%, transparent); color: var(--positive); }
.badge.fail { background: color-mix(in srgb, var(--error) 14%, transparent); color: var(--error); }
h3 { font-size: 15px; }
p, h3 { margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
code { font-size: 11px; overflow-wrap: anywhere; }
.name { font-weight: 600; }
.state { display: flex; align-items: center; gap: 8px; }
.actions { display: flex; gap: 4px; }
@container (max-width: 620px) {
  .media-row { grid-template-columns: 40px minmax(0, 1fr) auto; }
  .who, .how { grid-column: 2 / -1; }
  .actions { grid-area: 1 / 3; }
}
</style>
