<script setup lang="ts">
import { computed } from 'vue'
import AppDialog from '../ui/AppDialog.vue'
import CopyButton from '../ui/CopyButton.vue'
import Icon from '../ui/Icon.vue'
import { setups } from './setups'

const props = defineProps<{ root: string, openai: boolean }>()
const open = defineModel<boolean>('open')
const examples = computed(() => setups(props.root).filter((setup) => setup.protocol.startsWith('OpenAI') === props.openai))
</script>

<template>
  <AppDialog v-model:open="open" data-size="medium" labelledby="setup-title">
    <div class="row spread">
      <h2 id="setup-title">Setup examples</h2>
      <button class="icon-button" type="button" aria-label="Close" title="Close" @click="open = false"><Icon name="close" /></button>
    </div>
    <div class="dialog-body" tabindex="0" role="region" aria-labelledby="setup-title">
      <p class="small muted">Replace <code>YOUR_CLIENT_KEY</code> with one of your keys.</p>
      <section v-for="example in examples" :key="example.protocol">
        <h3>{{ example.protocol }}</h3>
        <p class="small muted">{{ example.file }}</p>
        <div class="embed">
          <pre><code>{{ example.json }}</code></pre>
          <CopyButton :label="`Copy ${example.protocol} setup`" :get-text="() => example.json" />
        </div>
      </section>
    </div>
  </AppDialog>
</template>

<style scoped>
section { display: grid; gap: 4px; }
h3 { font-size: 15px; }
.embed { position: relative; margin-block-start: 4px; }
pre { padding: 12px 48px 12px 12px; border: 1px solid var(--line); background: var(--surface); line-height: 1.6; white-space: pre-wrap; overflow-wrap: anywhere; scrollbar-gutter: auto; }
</style>
