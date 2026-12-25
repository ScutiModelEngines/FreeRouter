<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import { errorText, relative, useApi, usePoll, when } from '../dashboard/util'
import Icon from '../ui/Icon.vue'
import RetryButton from '../ui/RetryButton.vue'
import { press } from '../ui/usePress'
import { shown } from './text'

const api = useApi()
const id = useId()
const panel = ref<HTMLElement>()
const trash = ref<HTMLButtonElement>()
const open = ref(false)
const shakes = ref(0)
const readTo = ref(0)
const clearError = ref('')
const { data, error, restart } = usePoll((signal) => api.getNotifications(signal), 60_000)

const items = computed(() => data.value?.notifications ?? [])
const newest = computed(() => items.value[0]?.at ?? 0)
const unread = computed(() => items.value.filter((item) => item.unread && item.at > readTo.value).length)
const label = computed(() => unread.value ? `Notifications, ${unread.value} new` : 'Notifications')

watch(unread, (count, before) => { if (count > before) shakes.value++ })
watch([open, newest], async () => {
  if (!open.value || !unread.value) return
  const before = readTo.value
  readTo.value = newest.value
  // Not saved: the badge comes back.
  await api.putNotifications(newest.value, false).catch(() => { readTo.value = before })
})

async function clear() {
  clearError.value = ''
  const result = await press(trash.value!, () => api.putNotifications(newest.value, true), { lazy: true, tip: 'Cleared' })
  if (!result) return
  if (result.ok) await restart()
  else clearError.value = errorText(result.error)
}
</script>

<template>
  <div>
    <button type="button" class="icon-button bell" :popovertarget="id" :aria-expanded="open" :aria-label="label" title="Notifications" @click="shakes++">
      <!-- A new key mounts the icon again, which plays the shake. -->
      <Icon :key="shakes" name="bell" :class="{ shake: shakes }" />
      <span v-if="unread" class="badge" aria-hidden="true">{{ unread > 9 ? '9+' : unread }}</span>
    </button>
    <div :id="id" ref="panel" class="notifications" popover role="region" aria-label="Notifications" @toggle="open = ($event as ToggleEvent).newState === 'open'">
      <div class="head">
        <h2>Notifications</h2>
        <button ref="trash" type="button" class="icon-button" aria-label="Clear all" title="Clear all" :disabled="!items.length" @click="clear"><Icon name="trash" /></button>
      </div>
      <p v-if="clearError" class="note error" role="alert">{{ clearError }}</p>
      <p v-if="!data && error" class="note error" role="alert">{{ error }} <RetryButton :retry="restart" /></p>
      <p v-else-if="!data" class="note row muted" role="status"><span class="spinner" /> Loading…</p>
      <p v-else-if="!items.length" class="note muted">No notifications.</p>
      <ul v-else>
        <li v-for="{ item, look } in items.map((item) => ({ item, look: shown(item) }))" :key="item.kind + item.at">
          <RouterLink :to="look.to" @click="panel?.hidePopover()">
            <Icon :name="look.icon" :class="look.tone" />
            <span class="copy"><strong>{{ look.title }}</strong><span class="small muted">{{ look.detail }} · <span :title="when(item.at)">{{ relative(item.at) }}</span></span></span>
            <span v-if="item.unread" class="new" role="img" aria-label="New" />
          </RouterLink>
        </li>
      </ul>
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
/* The bell pulls the panel in, as in ClaudeBridge: --pull (styles/shell.css) runs from 0 (at rest) to 1 (gone). */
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
.head { display: flex; align-items: center; justify-content: space-between; min-height: 44px; padding: 6px 6px 6px var(--gutter); border-bottom: 1px solid var(--line); }
.note { padding: 16px var(--gutter); }
ul { max-height: min(420px, 60vh); margin: 0; padding: 4px 0; overflow-y: auto; scrollbar-gutter: stable; list-style: none; }
li + li { border-top: 1px solid var(--line); }
a { display: flex; align-items: flex-start; gap: 12px; min-height: 44px; padding: 10px calc(var(--gutter) - var(--sb)) 10px var(--gutter); border-radius: 0; color: var(--text); text-decoration: none; }
a:hover { background: var(--hover); }
a:active { background: var(--pressed-bg); }
a:focus-visible { outline-offset: -2px; }
a > .icon { margin-block-start: 2px; color: var(--muted); }
a > .icon.bad { color: var(--error); }
a > .icon.good { color: var(--positive); }
.copy { display: grid; flex: 1; min-width: 0; overflow-wrap: anywhere; }
.new { width: 8px; height: 8px; flex: none; margin-block-start: 7px; border-radius: 50%; background: var(--accent); }
@media (max-width: 767px) { .badge { top: 6px; right: 6px; } .notifications { --bell-x: calc(100% - 27px); --bell-y: -20px; } }
</style>
