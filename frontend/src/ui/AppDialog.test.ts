import { mount } from '@vue/test-utils'
import { expect, test } from 'vitest'
import AppDialog from './AppDialog.vue'
import '../views/testing'

test('a dialog without the dismissible prop closes on Escape', async () => {
  const dialog = mount(AppDialog, { props: { open: true }, attachTo: document.body })
  await dialog.trigger('cancel')
  expect(dialog.emitted('update:open')).toEqual([[false]])
})
