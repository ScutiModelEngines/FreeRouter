<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../ui/Icon.vue'
import MenuPopover from '../ui/MenuPopover.vue'

type Kind = { id: string; label: string; text: string; dot: string }

/** The kinds people try most stay in sight, the others are in the More menu. */
const MAIN = ['chat', 'image', 'speech', 'video']
// The full names of these do not fit under an icon.
const SHORT: Record<string, string> = { speech: 'Speech', transcription: 'Transcribe' }

const props = defineProps<{ kinds: Kind[]; current: string }>()
const router = useRouter()
const menu = ref<InstanceType<typeof MenuPopover>>()
const more = ref<HTMLButtonElement>()
const main = computed(() => MAIN.flatMap((id) => props.kinds.find((kind) => kind.id === id) ?? []))
const others = computed(() => props.kinds.filter((kind) => !MAIN.includes(kind.id)))
const other = computed(() => others.value.find((kind) => kind.id === props.current))
const at = computed(() => other.value ? main.value.length : Math.max(0, main.value.findIndex((kind) => kind.id === props.current)))

function open(id: string) {
  menu.value?.close()
  more.value?.focus()
  void router.push(`/playground/${id}`)
}
</script>

<template>
  <nav class="kinds" aria-label="Kinds" :style="{ '--at': at, '--n': main.length + (others.length ? 1 : 0) }">
    <RouterLink v-for="(item, index) in main" :key="item.id" class="kind" :to="`/playground/${item.id}`" :aria-current="index === at ? 'page' : undefined" :title="`${item.label}: ${item.text}`">
      <Icon :name="`m-${item.id}`" /><span>{{ SHORT[item.id] ?? item.label }}</span><i class="dot" :class="item.dot" aria-hidden="true" />
    </RouterLink>
    <template v-if="others.length">
      <button ref="more" class="kind" type="button" popovertarget="more-kinds" :aria-current="other ? 'page' : undefined" :aria-label="other ? `${other.label}, more kinds` : 'More kinds'">
        <Icon :name="other ? `m-${other.id}` : 'more'" /><span>{{ other ? SHORT[other.id] ?? other.label : 'More' }}</span><Icon name="down" class="down" />
      </button>
      <MenuPopover id="more-kinds" ref="menu" :anchor="more" aria-label="More kinds">
        <button v-for="item in others" :key="item.id" class="other" type="button" :aria-pressed="item.id === current" :title="item.text" @click="open(item.id)">
          <Icon :name="`m-${item.id}`" /><span>{{ item.label }}</span><i class="dot" :class="item.dot" aria-hidden="true" />
        </button>
      </MenuPopover>
    </template>
  </nav>
</template>

<style scoped>
.kinds { position: relative; display: grid; grid-auto-rows: 40px; align-content: start; padding: 4px; border-radius: var(--radius); background: var(--surface); }
.kinds::before { content: ""; position: absolute; inset: 4px 4px auto; height: 40px; border-radius: var(--radius); background: var(--pressed-bg); transform: translateY(calc(var(--at) * 100%)); transition: transform .18s ease; }
.kind { position: relative; display: flex; align-items: center; gap: 10px; min-width: 0; padding: 0 12px; border: 0; background: none; color: var(--muted); font-weight: 600; text-align: start; text-decoration: none; }
.kind:is(:hover, :active, [aria-current]):not(:disabled) { background: none; color: var(--text); }
.kind:focus-visible { outline-offset: -2px; }
.kind > span, .other > span { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.down { width: 14px; height: 14px; }
.other { display: flex; align-items: center; gap: 10px; text-align: start; }
@media (max-width: 899px) {
  .kinds { grid-template: 56px / repeat(var(--n), minmax(0, 1fr)); }
  .kinds::before { inset: 4px auto auto 4px; width: calc((100% - 8px) / var(--n)); height: 56px; transform: translateX(calc(var(--at) * 100%)); }
  .kind { flex-direction: column; justify-content: center; gap: 4px; padding: 0 2px; font-size: 12px; }
  .kind > span { flex: none; max-width: 100%; }
  .kind .dot { position: absolute; inset: 8px calc(50% - 18px) auto auto; width: 6px; height: 6px; }
  .down { display: none; }
}
</style>
