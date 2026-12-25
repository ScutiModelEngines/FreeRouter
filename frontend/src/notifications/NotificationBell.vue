<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import { useApi, usePoll } from '../dashboard/util'
import AppDialog from '../ui/AppDialog.vue'
import Icon from '../ui/Icon.vue'
import { narrow } from '../ui/narrow'
import NotificationList from './NotificationList.vue'
import { problems } from './problems'

const api = useApi()
const id = useId()
const panel = ref<HTMLElement>()
const open = ref(false)
const shakes = ref(0)
const readTo = ref(0)
const { data, error, restart } = usePoll((signal) => api.getNotifications(signal), 60_000)

const items = computed(() => data.value?.notifications)
const newest = computed(() => items.value?.[0]?.at ?? 0)
const unread = computed(() => items.value?.filter((item) => item.unread && item.at > readTo.value).length ?? 0)
const waiting = computed(() => unread.value + problems.value.length)
const label = computed(() => waiting.value ? `Notifications, ${waiting.value} new` : 'Notifications')

watch(waiting, (count, before) => { if (count > before) shakes.value++ })
watch(narrow, () => { open.value = false })
watch([open, newest], async () => {
  if (!open.value || !unread.value) return
  const before = readTo.value
  readTo.value = newest.value
  // Not saved: the badge comes back.
  await api.putNotifications(newest.value, false).catch(() => { readTo.value = before })
})

function show() {
  shakes.value++
  if (narrow.value) open.value = true
}
</script>

<template>
  <div>
    <button type="button" class="icon-button bell" :popovertarget="narrow ? undefined : id" :aria-haspopup="narrow ? 'dialog' : undefined" :aria-expanded="open" :aria-label="label" title="Notifications" @click="show">
      <!-- A new key mounts the icon again, which plays the shake. -->
      <Icon :key="shakes" name="bell" :class="{ shake: shakes }" />
      <span v-if="waiting" class="badge" aria-hidden="true">{{ waiting > 9 ? '9+' : waiting }}</span>
    </button>
    <AppDialog v-if="narrow" v-model:open="open" label="Notifications">
      <NotificationList :items="items" :error="error" :restart="restart" @leave="open = false" />
    </AppDialog>
    <div v-else :id="id" ref="panel" class="notifications" popover role="region" aria-label="Notifications" @toggle="open = ($event as ToggleEvent).newState === 'open'">
      <NotificationList :items="items" :error="error" :restart="restart" @leave="panel?.hidePopover()" />
    </div>
  </div>
</template>

<style scoped>
.bell { position: relative; }
.badge { position: absolute; top: 0; right: 0; display: grid; place-items: center; min-width: 15px; height: 15px; padding-inline: 3px; border-radius: 999px; background: var(--error); color: var(--bg); font-size: 9.5px; font-weight: 700; line-height: 1; font-variant-numeric: tabular-nums; pointer-events: none; }
.shake { transform-origin: 50% 10%; animation: shake 700ms ease-in-out; }
@keyframes shake {
  15% { transform: rotate(18deg); }
  30% { transform: rotate(-16deg); }
  45% { transform: rotate(12deg); }
  60% { transform: rotate(-9deg); }
  75% { transform: rotate(5deg); }
}
/* On PC. The bell pulls the panel in, as in ClaudeBridge: --pull (styles/shell.css) runs from 0 (at rest) to 1 (gone). */
.notifications {
  --pull: 1; --rest: calc(1 - var(--pull)); --bell-x: calc(100% - 16px); --bell-y: -24px;
  position: fixed; inset: calc(48px + env(safe-area-inset-top)) 8px auto auto; width: min(360px, calc(100vw - 16px));
  margin: 0; padding: 0; overflow: hidden; border: 0; border-radius: var(--radius); background: var(--float); color: var(--text); box-shadow: var(--lift);
  transform-origin: var(--bell-x) var(--bell-y);
  transform: rotate(calc(pow(var(--pull), 3) * 75deg)) scale(pow(var(--rest), 1.6), pow(var(--rest), .9)) perspective(600px) rotateX(calc(var(--pull) * 80deg));
  opacity: calc(var(--rest) * 8);
  transition: --pull 520ms cubic-bezier(.5, 0, .8, .4), display 520ms allow-discrete, overlay 520ms allow-discrete;
}
.notifications:not(:popover-open) { pointer-events: none; }
.notifications:popover-open { --pull: 0; transition-timing-function: cubic-bezier(.2, .6, .5, 1); }
@starting-style { .notifications:popover-open { --pull: 1; } }
@media (max-width: 767px) { .badge { top: 6px; right: 6px; } dialog { padding-inline: 0; } }
</style>
