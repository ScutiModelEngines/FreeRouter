<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Backup } from '../api/api'
import DownloadBackupDialog from '../backups/DownloadBackupDialog.vue'
import { restarted } from '../backups/restart'
import ConfirmDialog from '../dashboard/ConfirmDialog.vue'
import { errorText, useApi, usePoll, when } from '../dashboard/util'
import { useProblem } from '../notifications/problems'
import { size } from '../sessions/format'
import DataTable from '../ui/DataTable.vue'
import type { Column, RowAction } from '../ui/columns'
import Icon from '../ui/Icon.vue'
import { usePicked } from '../ui/usePicked'
import { press, pressOnly } from '../ui/usePress'
import '../dashboard/pages.css'

const KINDS = { daily: 'Daily', manual: 'By hand', restore: 'Before a restore' }
const COLUMNS: Column<Backup>[] = [
  { id: 'at', label: 'Made', width: 230, text: (row) => when(row.at) },
  { id: 'kind', label: 'Kind', width: 140, text: (row) => KINDS[row.kind] },
  { id: 'size', label: 'Size', width: 90, text: (row) => size(row.size) },
]

const api = useApi()
const { data, error, restart } = usePoll((signal) => api.listBackups(signal), 60_000)
useProblem(error, restart, () => !!data.value)
const makeButton = ref<HTMLButtonElement>()
const picker = ref<HTMLInputElement>()
const makeError = ref('')
const done = ref('')
const downloading = ref(false)
const restoring = ref(false)
const chosen = ref<Backup>()
/** From the computer; it wins over `chosen`. */
const file = ref<File>()
const source = computed(() => file.value ? `“${file.value.name}”` : `the backup of ${when(chosen.value?.at)}`)

const actions = (row: Backup): RowAction[] => [
  { id: 'download', label: 'Download', icon: 'download', primary: true, run: () => { chosen.value = row; done.value = ''; downloading.value = true } },
  { id: 'restore', label: 'Restore', icon: 'restore', primary: true, run: () => ask(row) },
  { id: 'delete', label: 'Delete', icon: 'trash', danger: true, run: () => askDelete([row]) },
]

function ask(row?: Backup, picked?: File) {
  chosen.value = row
  file.value = picked
  done.value = ''
  restoring.value = true
}
function pick() {
  const picked = picker.value!.files?.[0]
  picker.value!.value = '' // so the same file can be chosen again
  if (picked) ask(undefined, picked)
}

const { picked, chosen: marked, all, toggle, toggleAll, start, stop } = usePicked(() => data.value?.backups, (row) => row.name)
const deleting = ref(false)
const targets = ref<Backup[]>([])
/** The server makes the daily one again when it is missing. */
const today = computed(() => targets.value.some(({ name }) => name === new Date().toISOString().slice(0, 10)))
function askDelete(rows: Backup[]) {
  targets.value = rows
  done.value = ''
  deleting.value = true
}
async function remove() {
  await api.deleteBackups(targets.value.map((row) => row.name))
  done.value = targets.value.length > 1 ? `${targets.value.length} backups deleted.` : 'Backup deleted.'
  stop()
  void restart()
}

async function make() {
  makeError.value = ''
  const result = await press(makeButton.value!, async () => { await api.makeBackup(); await restart() }, { lazy: true, loading: 'Saving', done: 'Saved' })
  if (result && !result.ok) makeError.value = errorText(result.error)
}

async function restore() {
  const { boot } = await api.listBackups()
  await (file.value ? api.restoreBackupFile(file.value) : api.restoreBackup(chosen.value!.name))
  await restarted(api, boot)
  done.value = `Restored ${source.value}. The state from before is in the list, so you can go back.`
  void restart()
}
</script>

<template>
  <div class="page dash">
    <h2 class="sr-only">Backups</h2>
    <section class="bench-panel" aria-labelledby="backups-title">
      <header class="bench-head">
        <div class="intro">
          <h3 id="backups-title">Saved backups</h3>
          <p class="small muted">
            FreeRouter saves its settings, keys and model choices once a day and keeps the last 7 days, plus the last 7
            others. Session records, benchmark results, the admin password and the providers' own data are not in a backup.
            Backups are on the server's disk, so download one now and then.
          </p>
        </div>
        <div class="row">
          <template v-if="picked">
            <span class="small muted number" role="status">{{ marked.length }} selected</span>
            <button class="secondary" type="button" data-widest="None" :aria-label="all ? 'Select none' : 'Select all'" @click="toggleAll">{{ all ? 'None' : 'All' }}</button>
            <button class="error" type="button" aria-haspopup="dialog" :disabled="!marked.length" @click="pressOnly($event.currentTarget as HTMLElement); askDelete(marked)">Delete</button>
          </template>
          <template v-else>
            <button class="secondary" type="button" :disabled="!data" @click="press($event.currentTarget as HTMLElement, () => picker!.click(), { done: 'Opened' })">Restore file</button>
            <button ref="makeButton" class="primary" type="button" :disabled="!data" @click="make">Back up now</button>
          </template>
          <button class="icon-button" type="button" :aria-pressed="!!picked" :disabled="!picked && !data?.backups.length" aria-label="Select backups"
            :title="picked ? 'Stop selecting' : 'Select backups'" @click="pressOnly($event.currentTarget as HTMLElement); picked ? stop() : start()"><Icon name="select" /></button>
          <input ref="picker" type="file" accept=".zip,application/zip" hidden @change="pick">
        </div>
      </header>
      <p class="field-error" role="alert" :hidden="!makeError">{{ makeError }}</p>
      <p class="small positive" role="status" :hidden="!done">{{ done }}</p>
      <p v-if="error && !data" class="muted">Not loaded.</p>
      <DataTable v-else label="Saved backups" :columns="COLUMNS" :rows="data?.backups" :row-key="(row) => row.name" :actions="actions" :picked="picked" @pick="toggle"
        empty="No backups yet. Press Back up now to make the first one." />
      <p v-if="!data && !error" class="sr-only" role="status">Loading backups…</p>
    </section>

    <DownloadBackupDialog v-model:open="downloading" :backup="chosen" @saved="done = 'Backup downloaded.'" />
    <ConfirmDialog v-model:open="restoring" title="Restore this backup?" action="Restore" :work="restore">
      Settings, provider keys, client keys and model choices go back to {{ source }}. Later changes to them are lost, and
      an app whose client key is newer stops working. FreeRouter restarts, which cuts off running chats and takes up to
      half a minute. It saves the state of now first, so you can go back. You stay signed in.
    </ConfirmDialog>
    <ConfirmDialog v-model:open="deleting" :title="targets.length > 1 ? `Delete ${targets.length} backups?` : 'Delete this backup?'" action="Delete" :work="remove">
      {{ targets.length > 1 ? 'They are' : `The backup of ${when(targets[0]?.at)} is` }} removed from the server. This cannot be undone.
      {{ today ? 'FreeRouter makes a new daily backup of today within an hour.' : '' }}
    </ConfirmDialog>
  </div>
</template>

<style scoped>
.intro { flex: 1 1 320px; min-width: 0; }
.bench-head > .row { flex-wrap: nowrap; white-space: nowrap; }
</style>
