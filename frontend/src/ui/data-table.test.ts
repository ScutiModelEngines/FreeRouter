import { mount } from '@vue/test-utils'
import { afterEach, expect, test, vi } from 'vitest'
import { ref } from 'vue'
import { columnsThatFit } from './columns'
import type { RowAction } from './columns'
import DataTable from './DataTable.vue'
import { narrow } from './narrow'
import { usePicked } from './usePicked'

HTMLDialogElement.prototype.showModal = function () { this.open = true }
HTMLDialogElement.prototype.close = function () { this.open = false }
afterEach(() => { narrow.value = false; vi.restoreAllMocks() })

interface Row { name: string; state: string; size: string }
const columns = [
  { id: 'name', label: 'Name', width: 160, text: (row: Row) => row.name },
  { id: 'state', label: 'State', width: 100, text: (row: Row) => row.state },
  { id: 'size', label: 'Size', width: 100, text: (row: Row) => row.size },
]
const table = (width: number, actions?: () => RowAction[]) => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(width)
  return mount(DataTable<Row>, { props: { label: 'Files', columns, rows: [{ name: 'Report', state: 'Done', size: '12 MB' }], rowKey: (row: Row) => row.name, actions } })
}

test('the last columns go first, and the name always stays', () => {
  const names = (room: number) => columnsThatFit(columns, room).map((column) => column.id)
  expect(names(0)).toEqual(['name', 'state', 'size'])
  expect(names(360)).toEqual(['name', 'state', 'size'])
  expect(names(359)).toEqual(['name', 'state'])
  expect(names(50)).toEqual(['name'])
})

test('a hidden column is in the details that a press on the row opens', async () => {
  const page = table(300)
  await page.vm.$nextTick()
  expect(page.findAll('th').map((head) => head.text())).toEqual(['Name', 'State'])
  await page.get('.row-open').trigger('click')
  expect(page.get('dialog h2').text()).toBe('Report')
  expect(page.findAll('dialog dt').map((item) => item.text())).toEqual(['State', 'Size'])
  expect(page.get('dialog').text()).toContain('12 MB')
})

test('a row shows three actions at most and keeps the others behind the dots', async () => {
  const run = vi.fn()
  const page = table(900, () => ['Copy', 'Edit', 'Move', 'Archive', 'Delete'].map((label) => ({ id: label, label, icon: 'edit', run: () => run(label) })))
  const icons = () => page.findAll('.row-actions > button').map((button) => button.attributes('title'))
  expect(icons()).toEqual(['Copy', 'Edit', 'Move', 'More actions'])
  expect(page.findAll('.menu button').map((button) => button.text())).toEqual(['Archive', 'Delete'])
  await page.findAll('.menu button')[1].trigger('click')
  expect(run).toHaveBeenCalledWith('Delete')
  await page.get('.row-actions > button').trigger('click')
  expect(page.get('.row-actions > button').attributes('data-pressed')).toBe('')
  expect(page.find('dialog').exists()).toBe(false)
  narrow.value = true
  await page.vm.$nextTick()
  expect(icons()).toEqual(['Copy', 'More actions'])
})

test('while rows are chosen a press ticks the row, and the actions are away', async () => {
  const page = table(900, () => [{ id: 'edit', label: 'Edit', icon: 'edit', run: () => {} }])
  await page.setProps({ picked: new Set() })
  expect(page.find('.row-actions').exists()).toBe(false)
  const row = page.get('.row-open')
  expect([row.attributes('role'), row.attributes('aria-checked')]).toEqual(['checkbox', 'false'])
  await row.trigger('click')
  expect(page.emitted('pick')).toEqual([[page.props('rows')![0]]])
  expect(page.find('dialog').exists()).toBe(false)
  await page.setProps({ picked: new Set(['Report']) })
  expect(row.attributes('aria-checked')).toBe('true')
})

test('all rows can be chosen, and a row that is gone no longer counts', () => {
  const rows = ref(['a', 'b'])
  const { picked, chosen, all, toggle, toggleAll, start, stop } = usePicked(() => rows.value, (row) => row)
  start()
  toggle('a')
  expect([chosen.value, all.value]).toEqual([['a'], false])
  toggleAll()
  expect([chosen.value, all.value]).toEqual([['a', 'b'], true])
  rows.value = ['b']
  expect([chosen.value, all.value]).toEqual([['b'], true])
  toggleAll()
  expect(chosen.value).toEqual([])
  stop()
  expect(picked.value).toBeUndefined()
})
