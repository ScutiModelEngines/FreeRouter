<script setup lang="ts">
import { useId } from 'vue'
import AppDialog from '../ui/AppDialog.vue'
import CopyButton from '../ui/CopyButton.vue'

/** Open while there is a token. */
defineProps<{ token: string }>()
const emit = defineEmits<{ done: [] }>()
const id = useId()
const select = (event: FocusEvent) => (event.target as HTMLInputElement).select()
</script>

<template>
  <!-- Not dismissible: the key cannot be shown again. -->
  <AppDialog :open="!!token" :labelledby="id" :dismissible="false">
    <h2 :id="id">Copy the new key</h2>
    <p>It is shown only now.</p>
    <div class="key">
      <input class="mono" readonly aria-label="New client key" :value="token" @focus="select">
      <CopyButton label="Copy key" :get-text="() => token" />
    </div>
    <div class="dialog-actions">
      <button class="primary" type="button" autofocus @click="emit('done')">Done</button>
    </div>
  </AppDialog>
</template>

<style scoped>
.key { position: relative; margin-top: 8px; }
.key input { width: 100%; padding: 10px 44px 10px 12px; }
</style>
