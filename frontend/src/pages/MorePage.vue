<script setup lang="ts">
import { computed, inject } from 'vue'
import { NAV } from '../app.config'
import { BAR_PAGES, signOutKey } from '../shell/phone'
import { useNavOrder } from '../shell/useNavOrder'
import Icon from '../ui/Icon.vue'
import { dark, swapTheme, themeLabel } from '../ui/theme'

const { items } = useNavOrder(NAV)
const pages = computed(() => items.value.slice(BAR_PAGES))
const session = inject(signOutKey, undefined)
</script>

<template>
  <div class="page">
    <h2 class="sr-only">More</h2>
    <nav v-if="pages.length" aria-label="More pages">
      <ul class="list-group">
        <li v-for="page in pages" :key="page.to">
          <RouterLink :to="page.to"><Icon :name="page.icon" /><span class="grow">{{ page.label }}</span><Icon name="chevron" /></RouterLink>
        </li>
      </ul>
    </nav>
    <ul class="list-group">
      <li><button type="button" @click="swapTheme"><Icon :name="dark ? 'sun' : 'moon'" /><span class="grow">{{ themeLabel }}</span></button></li>
      <li v-if="session">
        <button type="button" :aria-disabled="session.leaving.value || undefined" @click="session.signOut">
          <span v-if="session.leaving.value" class="spinner" /><Icon v-else name="logout" /><span class="grow">Sign out</span>
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.list-group { margin: 0; padding: 0; border: 1px solid var(--line); border-radius: var(--radius); list-style: none; overflow: clip; }
.list-group > li + li { border-top: 1px solid var(--line); }
.list-group > li > :is(a, button) { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 44px; padding: 8px 12px; }
.list-group > li > :is(a, button) { border: 0; border-radius: 0; color: var(--text); text-align: start; text-decoration: none; }
.list-group > li > :is(a, button):hover:not(:disabled) { background: var(--hover); }
.list-group > li > :is(a, button):active:not(:disabled) { background: var(--pressed-bg); transform: none; }
.list-group :focus-visible { outline-offset: -2px; }
.list-group { background: var(--surface); }
.list-group > li > :is(a, button) { min-height: 52px; padding-inline: var(--gutter); font-size: 15px; }
.icon { color: var(--muted); }
.spinner { width: 17px; height: 17px; flex: none; }
</style>
