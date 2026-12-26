import { flushPromises } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { ApiError } from '../api/api'
import { open, refuse } from './testing'

const button = (page: Awaited<ReturnType<typeof open>>['page'], text: string) => page.findAll('dialog[open] button').find((item) => item.text().startsWith(text))!

test('a restore waits through the restart and then says so', async () => {
  const { page, api } = await open('/backups')
  const restore = vi.spyOn(api, 'restoreBackup')
  const before = await api.listBackups()
  await page.find('button[aria-label^="Restore: "]').trigger('click')
  vi.useFakeTimers()
  const list = vi.spyOn(api, 'listBackups').mockResolvedValueOnce(before).mockRejectedValueOnce(new ApiError('down', 0)).mockResolvedValueOnce(before)
  await button(page, 'Restore').trigger('click')
  await vi.advanceTimersByTimeAsync(2500)
  expect(restore).toHaveBeenCalledWith(before.backups[0].name)
  expect(page.find('dialog[open]').exists()).toBe(true)
  await vi.advanceTimersByTimeAsync(1500)
  expect(list.mock.calls.length).toBeGreaterThanOrEqual(4)
  expect(page.find('dialog[open]').exists()).toBe(false)
  expect(page.text()).toContain('Restored the backup of')
  expect(page.text()).toContain('Before a restore')
})

test('a chosen file is sent, and a refused one says why', async () => {
  const { page, api } = await open('/backups', { restoreBackupFile: refuse(400, 'This backup is damaged.') })
  const send = vi.spyOn(api, 'restoreBackupFile')
  const file = new File(['x'], 'mine.zip')
  const input = page.find('input[type=file]')
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  expect(page.find('dialog[open]').text()).toContain('mine.zip')
  await button(page, 'Restore').trigger('click')
  await flushPromises()
  expect(send).toHaveBeenCalledWith(file)
  expect(page.find('dialog[open]').text()).toContain('This backup is damaged.')
})

test('a download needs the password, and a wrong one keeps the dialog', async () => {
  const { page, api } = await open('/backups', { downloadBackup: refuse(403, 'Wrong password.') })
  const download = vi.spyOn(api, 'downloadBackup')
  await page.find('button[aria-label^="Download: "]').trigger('click')
  await page.find('dialog[open] form').trigger('submit')
  expect(download).not.toHaveBeenCalled()
  await page.find('dialog[open] input').setValue('a wrong password')
  await page.find('dialog[open] form').trigger('submit')
  await flushPromises()
  expect(page.find('dialog[open]').text()).toContain('Wrong password.')
})

test('one backup or several go after a question', async () => {
  const { page, api } = await open('/backups')
  const remove = vi.spyOn(api, 'deleteBackups')
  const names = (await api.listBackups()).backups.map((row) => row.name)
  await page.find('button[aria-label^="Delete: "]').trigger('click')
  expect(remove).not.toHaveBeenCalled()
  await button(page, 'Delete').trigger('click')
  await flushPromises()
  expect(remove).toHaveBeenLastCalledWith([names[0]])

  await page.find('button[aria-label="Select backups"]').trigger('click')
  expect(page.findAll('.bench-head button').find((item) => item.text() === 'Delete')!.attributes('disabled')).toBeDefined()
  for (const row of page.findAll('[role=checkbox]')) await row.trigger('click')
  expect(page.text()).toContain('2 selected')
  await page.findAll('.bench-head button').find((item) => item.text() === 'Delete')!.trigger('click')
  expect(page.find('dialog[open]').text()).toContain('Delete 2 backups?')
  // The button still shows the result of the first delete for a second.
  await vi.waitFor(() => expect(button(page, 'Delete')).toBeDefined(), 2000)
  await button(page, 'Delete').trigger('click')
  await flushPromises()
  expect(remove).toHaveBeenLastCalledWith(names.slice(1))
  expect(page.text()).toContain('No backups yet')
  expect(page.find('[role=checkbox]').exists()).toBe(false)
})
