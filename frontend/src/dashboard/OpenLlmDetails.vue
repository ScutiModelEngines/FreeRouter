<script setup lang="ts">
import { computed } from 'vue'
import type { OverviewProvider } from '../api/api'
import Icon from '../ui/Icon.vue'
import FreeModelsField from './FreeModelsField.vue'
import { count, useApi, usePoll } from './util'

const props = defineProps<{ provider: OverviewProvider }>()
const api = useApi()
const { data, error } = usePoll((signal) => api.listConnections(signal))
const connection = computed(() => data.value?.find((item) => item.id === props.provider.id))
</script>

<template>
  <div class="page dash">
    <section class="connections-card">
      <p>{{ provider.label }} is hosted by others and cannot be shown inside FreeRouter.</p>
      <dl class="dash-facts">
        <dt>Connection</dt><dd>{{ provider.connected ? 'Connected' : 'Not connected' }}</dd>
        <dt>Address</dt><dd>{{ connection?.url ?? 'No data' }}</dd>
        <dt>Key</dt><dd>{{ connection ? (connection.accounts.length > 1 ? `${connection.accounts.length} accounts` : connection.has_key ? 'Saved' : 'Not saved') : 'No data' }}</dd>
        <dt>Usable routes</dt><dd>{{ count(provider.available) }}</dd>
        <dt>Disabled routes</dt><dd>{{ count(provider.disabled) }}</dd>
        <dt>Cooled routes</dt><dd>{{ count(provider.cooled) }}</dd>
      </dl>
      <p v-if="error" class="field-error" role="alert">{{ error }}</p>
      <div class="row wrap">
        <a class="secondary" href="https://www.openllm.sh" target="_blank" rel="noopener noreferrer"><Icon name="external" />Open openllm.sh</a>
        <RouterLink to="/connections">Edit the connection</RouterLink>
      </div>
    </section>
    <section v-if="connection?.free_models" class="connections-card">
      <FreeModelsField :models="connection.free_models" :save="api.putOpenLlmFreeModels" />
    </section>
  </div>
</template>
