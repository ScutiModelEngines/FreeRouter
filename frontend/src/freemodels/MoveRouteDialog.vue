<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import type { FreeModel, Movable } from '../api/api'
import { errorText } from '../dashboard/util'
import AppDialog from '../ui/AppDialog.vue'
import Icon from '../ui/Icon.vue'
import PageNav from '../ui/PageNav.vue'
import { usePages } from '../ui/usePages'
import { routerLabel, tierLabel } from './constants'
import { namedMatches } from './named-filter'

/** Chooses the named model that a route, or every route of `from`, belongs to. */
const props = defineProps<{ what: Movable | null; from: FreeModel | null; models: FreeModel[]; move: (what: Movable, to: string) => Promise<void> }>()
const open = defineModel<boolean>('open', { required: true })

const id = useId()
const query = ref('')
const error = ref('')
const saving = ref('')

const PAGE_SIZE = 50
const found = computed(() => open.value
  ? props.models.filter((model) => model.id !== props.from?.id && namedMatches(model, { query: query.value, router: '', tier: '' })) : [])
const { page, offset } = usePages(() => found.value.length, PAGE_SIZE)
const list = ref<HTMLElement>()
watch([query, page], () => { if (list.value) list.value.scrollTop = 0 })
watch(query, () => { page.value = 0 })
watch(open, () => { query.value = error.value = '' })

const title = computed(() => props.what && 'router' in props.what ? 'Move route' : 'Move all routes')
const subject = computed(() => {
  if (props.what && 'router' in props.what) return `${props.what.model_id} from ${routerLabel(props.what.router)} will answer for the model you choose.`
  return `Every route of ${props.from ? tierLabel(props.from) : 'this model'}, also ones found later, will answer for the model you choose.`
})

async function choose(model: FreeModel) {
  if (saving.value || !props.what) return
  saving.value = model.id
  error.value = ''
  try {
    await props.move(props.what, model.id)
    open.value = false
  } catch (caught) {
    error.value = errorText(caught)
  } finally {
    saving.value = ''
  }
}
</script>

<template>
  <AppDialog v-model:open="open" data-size="medium" :labelledby="`${id}-title`" :dismissible="!saving">
    <div class="row spread">
      <h2 :id="`${id}-title`">{{ title }}</h2>
      <button class="icon-button" type="button" aria-label="Close" title="Close" :disabled="!!saving" @click="open = false"><Icon name="close" /></button>
    </div>
    <div class="picker">
      <input v-model="query" type="search" autofocus placeholder="Search named models" aria-label="Search named models" autocomplete="off" spellcheck="false">
      <p class="small muted">{{ subject }}</p>
      <div ref="list" class="scroll" tabindex="0">
        <ul class="list" aria-label="Named models">
          <li v-for="model in found.slice(offset, offset + PAGE_SIZE)" :key="model.id">
            <button type="button" class="option" :aria-busy="saving === model.id" @click="choose(model)">
              <span class="grow"><strong>{{ tierLabel(model) }}</strong><span class="small muted">{{ model.routes?.length ?? 0 }} catalog route{{ model.routes?.length === 1 ? '' : 's' }}</span></span>
              <span v-if="saving === model.id" class="spinner" /><Icon v-else-if="model.pinned" name="pin" />
            </button>
          </li>
          <li v-if="!found.length" class="empty muted small">No model matches.</li>
        </ul>
      </div>
      <PageNav v-model:page="page" :total="found.length" :size="PAGE_SIZE" />
      <p class="field-error" role="alert">{{ error }}</p>
    </div>
  </AppDialog>
</template>
