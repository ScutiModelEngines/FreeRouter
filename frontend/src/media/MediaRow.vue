<script setup lang="ts">
import { computed, ref } from 'vue'
import type { MediaKind } from '../api/api'
import { providerLabel } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import MediaDetails from './MediaDetails.vue'
import { lastUse, modelName, stateOf } from './state'

const props = defineProps<{ kind: MediaKind }>()
const emit = defineEmits<{ choose: [] }>()

const state = computed(() => stateOf(props.kind))
const last = computed(() => lastUse(props.kind))
const open = ref(false)
</script>

<template>
  <li class="media-row">
    <span class="badge" :class="state.dot"><Icon :name="`m-${kind.id}`" /></span>
    <div class="what">
      <h3><button class="row-open" type="button" aria-haspopup="dialog" @click="open = true">{{ kind.label }}</button></h3>
      <code class="small muted">{{ kind.path }}</code>
    </div>
    <div class="who">
      <p class="name" :title="kind.current?.model_id">{{ kind.current ? modelName(kind.current) : 'No model' }}</p>
      <p class="small muted">{{ kind.current ? `${providerLabel(kind.current.router)} · ${kind.chosen ? 'chosen' : 'automatic'}` : `${kind.options} to choose from` }}</p>
    </div>
    <div class="how">
      <p class="state"><span class="dot" :class="state.dot" aria-hidden="true" />{{ state.text }}</p>
      <p class="small muted" :title="kind.last?.message ?? last">{{ last }}</p>
    </div>
    <div class="actions">
      <RouterLink class="icon-button" :to="`/playground/${kind.id}`" :aria-label="`Test ${kind.label} in the Playground`" title="Test in the Playground"><Icon name="playground" /></RouterLink>
      <button class="icon-button" type="button" aria-haspopup="dialog" :disabled="!kind.options" :aria-label="`Choose the ${kind.label} model`" title="Choose model" @click="emit('choose')"><Icon name="edit" /></button>
    </div>
    <MediaDetails v-model:open="open" :kind="kind" />
  </li>
</template>

<style scoped>
.media-row { position: relative; display: grid; grid-template-columns: 40px minmax(0, 1.2fr) minmax(0, 1.3fr) minmax(0, 1.3fr) auto; align-items: center; gap: 4px 16px; min-height: 68px; padding: 10px var(--gutter); border-top: 1px solid var(--line); }
.media-row:first-child { border-top: 0; }
.badge { display: grid; place-items: center; width: 40px; height: 40px; border-radius: var(--radius); background: var(--hover); color: var(--muted); }
.badge.ok { background: color-mix(in srgb, var(--positive) 14%, transparent); color: var(--positive); }
.badge.fail { background: color-mix(in srgb, var(--error) 14%, transparent); color: var(--error); }
h3 { font-size: 15px; }
p, h3 { margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
code { font-size: 11px; overflow-wrap: anywhere; }
.name { font-weight: 600; }
.state { display: flex; align-items: center; gap: 8px; }
.actions { position: relative; z-index: 1; display: flex; gap: 4px; }
@container (max-width: 620px) {
  .media-row { grid-template-columns: minmax(0, 1fr) auto; row-gap: 10px; padding-block: 16px; }
  .badge { display: none; }
  .who, .how { grid-column: 1 / -1; }
  .actions { grid-area: 1 / 2; }
}
</style>
