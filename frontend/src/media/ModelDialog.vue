<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, useId, watch } from 'vue'
import type { MediaKind, MediaModel } from '../api/api'
import { errorText, providerLabel, useApi } from '../dashboard/util'
import AppDialog from '../ui/AppDialog.vue'
import Icon from '../ui/Icon.vue'
import PageNav from '../ui/PageNav.vue'
import { usePages } from '../ui/usePages'
import { modelName } from './state'

const props = defineProps<{ kind?: MediaKind }>()
const emit = defineEmits<{ saved: [kind: MediaKind] }>()
const open = defineModel<boolean>('open', { required: true })

const api = useApi()
const id = useId()
const models = shallowRef<MediaModel[]>()
const error = ref('')
const query = ref('')
const saving = ref<string>()
let loading: AbortController | undefined

async function load() {
  loading?.abort()
  const mine = loading = new AbortController()
  models.value = undefined
  error.value = ''
  try {
    const { models: found } = await api.getMediaModels(props.kind!.id, mine.signal)
    if (!mine.signal.aborted) models.value = found
  } catch (caught) {
    if (!mine.signal.aborted) error.value = errorText(caught)
  }
}
watch(open, (now) => {
  if (!now) return loading?.abort()
  query.value = ''
  page.value = 0
  void load()
})
onBeforeUnmount(() => loading?.abort())

const PAGE_SIZE = 50
const found = computed(() => {
  const words = query.value.toLowerCase().split(/\s+/).filter(Boolean)
  const list = models.value?.filter((model) => words.every((word) => `${model.model_id} ${providerLabel(model.router)}`.toLowerCase().includes(word))) ?? []
  return [...list.filter((model) => model.free), ...list.filter((model) => !model.free)]
})
const { page, offset } = usePages(() => found.value.length, PAGE_SIZE)
watch(query, () => { page.value = 0 })

const keyOf = (model: { router: string; model_id: string } | null) => model ? `${model.router} ${model.model_id}` : ''
const chosen = computed(() => keyOf(props.kind?.chosen ?? null))

async function choose(model: MediaModel | null) {
  if (saving.value !== undefined) return
  saving.value = keyOf(model)
  error.value = ''
  try {
    emit('saved', await api.putMediaModel(props.kind!.id, model && { router: model.router, model_id: model.model_id }))
    open.value = false
  } catch (caught) {
    error.value = errorText(caught)
  } finally {
    saving.value = undefined
  }
}
</script>

<template>
  <AppDialog v-model:open="open" data-size="medium" :labelledby="`${id}-title`">
    <div class="row spread">
      <h2 :id="`${id}-title`">{{ kind?.label }} model</h2>
      <button class="icon-button" type="button" aria-label="Close" title="Close" @click="open = false"><Icon name="close" /></button>
    </div>
    <div class="picker">
      <input v-model="query" type="search" autofocus placeholder="Search model or provider" aria-label="Search models" autocomplete="off" spellcheck="false">
      <p class="small muted">{{ kind?.one_model ? 'Vectors of different models do not mix, so only the model you choose answers. Changing it later means embedding your texts again.' : 'Your choice goes first. If it fails, a free model takes over.' }}</p>
      <div class="scroll" tabindex="0">
        <ul class="list" :aria-label="`${kind?.label} models`" :aria-busy="!models && !error">
          <li v-if="models && !kind?.one_model && !query && !page">
            <button type="button" class="option" :aria-pressed="!chosen" @click="choose(null)">
              <span class="grow"><strong>Automatic</strong><span class="small muted">Free models only</span></span>
              <span v-if="saving === ''" class="spinner" /><Icon v-else-if="!chosen" name="check" />
            </button>
          </li>
          <li v-for="model in found.slice(offset, offset + PAGE_SIZE)" :key="keyOf(model)">
            <button type="button" class="option" :aria-pressed="keyOf(model) === chosen" @click="choose(model)">
              <span class="grow"><strong>{{ modelName(model) }}</strong><span class="small muted">{{ providerLabel(model.router) }}</span></span>
              <span v-if="!model.free" class="small unknown">Price not known, may cost</span>
              <span v-if="saving === keyOf(model)" class="spinner" /><Icon v-else-if="keyOf(model) === chosen" name="check" />
            </button>
          </li>
          <template v-if="!models && !error"><li v-for="n in 6" :key="n" class="ghost" /></template>
          <li v-if="models && !found.length" class="empty muted small">{{ query ? 'No model matches.' : 'No provider offers one.' }}</li>
        </ul>
      </div>
      <PageNav v-model:page="page" :total="found.length" :size="PAGE_SIZE" />
      <p class="field-error" role="alert">{{ error }} <button v-if="error && !models" class="secondary" type="button" @click="load">Retry</button></p>
    </div>
  </AppDialog>
</template>

<style scoped>
.picker { flex: 1; display: flex; flex-direction: column; gap: 10px; min-height: 0; }
.picker input { width: 100%; padding: 6px 10px; }
.scroll { flex: 1; display: grid; min-height: 0; margin-inline-end: calc(-1 * var(--sb)); overflow-y: auto; scrollbar-gutter: stable; }
.list { min-width: 0; margin: 0; padding: 0; overflow: clip; list-style: none; border-radius: var(--radius); background: var(--surface); }
.list li + li { border-top: 1px solid var(--line); }
.option { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 52px; padding: 6px 12px; border: 0; border-radius: 0; background: none; text-align: start; }
.option:hover { background: var(--hover); }
.option[aria-pressed=true] { background: var(--accent-soft); }
.option:focus-visible { outline-offset: -2px; }
.option .grow { display: grid; min-width: 0; }
.option strong { overflow-wrap: anywhere; }
.unknown { color: var(--error); text-align: end; }
.ghost { height: 52px; background: var(--hover); animation: freemodels-pulse 1.2s ease-in-out infinite; }
.empty { padding: 16px; }
.field-error { min-height: 1lh; margin: 0; }
</style>
