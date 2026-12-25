import { mount } from '@vue/test-utils'
import { afterEach, expect, test } from 'vitest'
import type { FreeModel, FreeModels } from '../api/api'
import { portrait } from '../ui/portrait'
import HomeModels from './HomeModels.vue'

afterEach(() => { portrait.value = false })

const model = (id: string, more: Partial<FreeModel> = {}) => ({ id, label: id, tier: null, available: true, pinned: true, routes: [], ...more }) as unknown as FreeModel

const named = [model('loose', { pinned: false }), ...[1, 2, 3, 4, 5].map((n) => model(`pin ${n}`))]
const data = { tiers: [model('freemodels-light')], named_models: named } as unknown as FreeModels
const show = () => mount(HomeModels, { props: { data, loading: false }, global: { stubs: { RouterLink: true } } })
const titles = (box: Pick<ReturnType<typeof show>, 'findAll'>) => box.findAll('.model-card .title strong').map((title) => title.text())

test('portrait shows the tiers, then only the first four pinned models in the other tab', async () => {
  portrait.value = true
  const page = show()
  expect(titles(page)).toHaveLength(1)
  await page.get('[role=tab]').trigger('keydown', { key: 'ArrowRight' })
  expect(page.get('[aria-selected=true]').text()).toBe('Pinned models')
  expect(titles(page)).toEqual(['pin 1', 'pin 2', 'pin 3', 'pin 4'])
  await page.get('.model-card').trigger('click')
  expect(page.emitted('open')).toEqual([[named[1], 'named']])
})

test('landscape shows both groups without tabs, and a card opens as its own kind', async () => {
  const page = show()
  expect(page.find('[role=tab]').exists()).toBe(false)
  const [tiers, pinned] = page.findAll('.group')
  expect(titles(tiers)).toHaveLength(1)
  expect(titles(pinned)).toEqual(['pin 1', 'pin 2', 'pin 3', 'pin 4'])
  await pinned.get('.model-card').trigger('click')
  await tiers.get('.model-card').trigger('click')
  expect(page.emitted('open')).toEqual([[named[1], 'named'], [data.tiers[0], 'tier']])
})
