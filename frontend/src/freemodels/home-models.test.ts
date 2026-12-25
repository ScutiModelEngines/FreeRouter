import { mount } from '@vue/test-utils'
import { expect, test } from 'vitest'
import type { FreeModel, FreeModels } from '../api/api'
import HomeModels from './HomeModels.vue'

const model = (id: string, more: Partial<FreeModel> = {}) => ({ id, label: id, tier: null, available: true, pinned: true, routes: [], ...more }) as unknown as FreeModel

test('shows the tiers, then only the first four pinned models', async () => {
  const named = [model('loose', { pinned: false }), ...[1, 2, 3, 4, 5].map((n) => model(`pin ${n}`))]
  const data = { tiers: [model('freemodels-light')], named_models: named } as unknown as FreeModels
  const page = mount(HomeModels, { props: { data, loading: false }, global: { stubs: { RouterLink: true } } })
  const titles = () => page.findAll('.model-card .title strong').map((title) => title.text())
  expect(titles()).toHaveLength(1)
  await page.get('[role=tab]').trigger('keydown', { key: 'ArrowRight' })
  expect(page.get('[aria-selected=true]').text()).toBe('Pinned models')
  expect(titles()).toEqual(['pin 1', 'pin 2', 'pin 3', 'pin 4'])
  await page.get('.model-card').trigger('click')
  expect(page.emitted('open')).toEqual([[named[1], 'named']])
})
