import type { Backup, Transport } from './types'

export function fakeBackups(): Pick<Transport, 'listBackups' | 'makeBackup' | 'deleteBackups' | 'downloadBackup' | 'restoreBackup' | 'restoreBackupFile'> {
  const now = Math.floor(Date.now() / 1000)
  let boot = 1
  let count = 0
  let backups: Backup[] = [0, 1, 2].map((days) => ({ name: `demo-day-${days}`, kind: 'daily', at: now - days * 86400 - 3600, size: 412_000 - days * 3000 }))
  const add = (kind: Backup['kind']) => { backups.unshift({ name: `demo-${kind}-${++count}`, kind, at: Math.floor(Date.now() / 1000), size: 412_000 }) }
  const restore = async () => { add('restore'); boot++ }
  return {
    async listBackups() { return { boot: String(boot), backups: structuredClone(backups) } },
    async makeBackup() { add('manual') },
    async deleteBackups(names) { backups = backups.filter((row) => !names.includes(row.name)) },
    async downloadBackup() { return new Blob(['demo']) },
    restoreBackup: restore,
    restoreBackupFile: restore,
  }
}
