<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import type { MediaKind, MediaKindId } from '../api/api'
import { providerLabel } from '../dashboard/util'
import type { RowAction } from '../ui/columns'
import Icon from '../ui/Icon.vue'
import { remembered } from '../ui/remembered'
import MediaDetails from './MediaDetails.vue'
import { groupsOf, stateOf } from './state'

/** Without `kinds` it shows skeletons. */
const props = defineProps<{ kinds?: MediaKind[] }>()
const emit = defineEmits<{ choose: [id: MediaKindId] }>()
const router = useRouter()

const groups = computed(() => groupsOf(props.kinds ?? []))
const blanks = remembered('media', [2, 4, 2], () => props.kinds && groups.value.map((group) => group.kinds.length))
const id = ref<MediaKindId>()
const chosen = computed(() => props.kinds?.find((kind) => kind.id === id.value))
const open = ref(false)

const needsModel = (kind: MediaKind) => kind.state === 'choose' && kind.options > 0
function note(kind: MediaKind) {
  if (kind.state !== 'ready' || !kind.current) return stateOf(kind).text
  return kind.current.model_id === 'auto' ? `${providerLabel(kind.current.router)}, automatic` : kind.current.model_id
}
function press(kind: MediaKind) {
  if (needsModel(kind)) return emit('choose', kind.id)
  id.value = kind.id
  open.value = true
}

const actions = computed<RowAction[]>(() => chosen.value ? [
  { id: 'choose', label: 'Choose model', icon: 'edit', primary: true, disabled: !chosen.value.options, run: () => emit('choose', chosen.value!.id) },
  { id: 'test', label: 'Test', icon: 'playground', primary: true, run: () => router.push(`/playground/${chosen.value!.id}`) },
] : [])
</script>

<template>
  <section v-for="group in groups" :key="group.title" class="media-group" :aria-label="group.title">
    <header><h3>{{ group.title }}</h3><span class="muted small">{{ group.kinds.length }}</span></header>
    <ul role="list">
      <li v-for="kind in group.kinds" :key="kind.id">
        <button class="media-card" type="button" aria-haspopup="dialog" @click="press(kind)">
          <span class="badge"><Icon :name="`m-${kind.id}`" /></span>
          <span class="dot" :class="stateOf(kind).dot" aria-hidden="true" />
          <strong>{{ kind.label }}</strong>
          <span class="small" :class="stateOf(kind).dot === 'fail' ? 'error-text' : needsModel(kind) ? 'todo' : 'muted'">{{ note(kind) }}</span>
        </button>
      </li>
    </ul>
  </section>
  <template v-if="!kinds">
    <section v-for="(cards, index) in blanks" :key="index" class="media-group" aria-hidden="true">
      <header><h3><span class="dash-value wide" /></h3></header>
      <ul>
        <li v-for="n in cards" :key="n"><span class="media-card"><span class="badge" /><strong><span class="dash-value wide" /></strong><span class="small"><span class="dash-value" /></span></span></li>
      </ul>
    </section>
  </template>
  <MediaDetails v-if="chosen" v-model:open="open" :kind="chosen" :actions="actions" />
</template>

<style scoped>
.media-group { display: grid; gap: 12px; }
header { display: flex; align-items: baseline; justify-content: space-between; }
h3 { margin: 0; font-size: 15px; }
ul { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; margin: 0; padding: 0; list-style: none; }
li { display: grid; min-width: 0; }
.media-card { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-content: start; row-gap: 2px; min-width: 0; padding: 14px; border: 0; border-radius: 12px; background: var(--surface); color: var(--text); text-align: start; }
.media-card > :not(.badge, .dot) { grid-column: 1 / -1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.badge { display: grid; place-items: center; width: 36px; height: 36px; margin-block-end: 10px; border-radius: var(--radius); background: var(--hover); }
.badge .icon { width: 20px; height: 20px; }
.dot { margin: 4px; }
.error-text { color: var(--error); }
.todo { color: var(--accent); font-weight: 600; }
.media-card:hover .badge { background: var(--pressed-bg); }
@media (max-width: 767px) {
  ul { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  /* A card without a neighbour takes the whole row, so no group leaves a hole. */
  li:last-child:nth-child(odd) { grid-column: 1 / -1; }
}
</style>
