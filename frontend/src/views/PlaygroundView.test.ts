import { flushPromises } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { fakeTransport } from '../api/fake'
import { when } from '../dashboard/util'
import { open } from './testing'

test('playground: every kind has its own example, runs, and keeps its input and answer', async () => {
  const { page, router } = await open('/playground/rerank')
  const field = () => page.find('.inputs :is(input, textarea)')
  const answer = () => page.find('.answer').text()
  const show = async (kind: string) => { await router.push(`/playground/${kind}`); await flushPromises() }
  expect((field().element as HTMLInputElement).value).toBe('What do cats eat?')
  await field().setValue('What do dogs do?')
  await page.find('form').trigger('submit')
  await show('decision') // the rerank test goes on
  expect((field().element as HTMLTextAreaElement).value).toBe('My order arrived broken, I want my money back.')
  await page.find('form').trigger('submit')
  await vi.waitFor(() => expect(answer()).toContain('answered in'), 3000)
  await show('rerank')
  await vi.waitFor(() => expect(answer()).toContain('0.980'), 3000)
  expect((field().element as HTMLInputElement).value).toBe('What do dogs do?')

  await show('transcription')
  await page.find('form').trigger('submit')
  expect(answer()).toBe('Choose a file first.')
  await show('video')
  await page.find('form').trigger('submit')
  await vi.waitFor(() => expect(answer()).toContain('limit exhausted'), 3000)
  page.unmount()
})

test('playground: one button names the kind, its menu opens the others', async () => {
  const { page, router } = await open('/playground')
  expect(page.get('.play-kind').text()).toBe('Chat')
  await vi.waitFor(() => expect(page.findAll('.kind')).toHaveLength(10))
  await page.findAll('.kind').find((button) => button.text() === 'Rerank')!.trigger('click')
  await vi.waitFor(() => expect(page.get('.play-kind').text()).toBe('Rerank'))
  expect(router.currentRoute.value.path).toBe('/playground/rerank')
  page.unmount()
})

test('playground: chat streams, keeps its turns, gives a failed question back and can be stopped', async () => {
  const chat = vi.fn(fakeTransport().chat)
  const { page, router } = await open('/playground', { chat })
  const button = (label: string) => page.findAll('.chat button').find((item) => item.text() === label || item.attributes('aria-label') === label)!
  const send = async (text: string) => { await page.find('.chat textarea').setValue(text); await page.find('.chat form').trigger('submit') }
  const field = () => (page.find('.chat textarea').element as HTMLTextAreaElement).value
  expect(page.get('.model-pick').text()).toBe('Standard') // the demo has no route on Light
  await send('one two')
  await router.push('/playground/rerank') // the answer goes on
  await flushPromises()
  await router.push('/playground/chat')
  await vi.waitFor(() => expect(page.find('.thread').text()).toMatch(/demo\/slow-1 did not answer \(17.0 s\).*message 1: one two.*OmniRoute · demo\/chat-1:free/s), 3000)

  await send('fail')
  await vi.waitFor(() => expect(page.find('.chat [role=alert]').text()).toMatch(/no route answered.*slow-1 did not answer.*chat-1:free is at its limit/), 3000)
  expect(page.findAll('.message')).toHaveLength(2)
  expect(field()).toBe('fail')

  await send('again')
  expect(chat.mock.lastCall![1].map((message) => message.role)).toEqual(['user', 'assistant', 'user'])
  await vi.waitFor(() => expect(page.findAll('.message')[3].text()).toContain('Demo'), 3000)
  await button('Stop').trigger('click')
  await vi.waitFor(() => expect(page.findAll('.message')[3].text()).toContain('Stopped after'), 3000)
  await button('New chat').trigger('click')
  expect(page.findAll('.message')).toHaveLength(0)
  page.unmount()
})

test('playground: chat starts on Light when Light has a route', async () => {
  const choices = await fakeTransport().getFreeModelsChoices()
  const models = choices.models.map((model) => ({ ...model, available: true }))
  const { page } = await open('/playground', { getFreeModelsChoices: async () => ({ ...choices, models }) })
  const picker = page.get('.model-pick')
  expect(picker.text()).toBe('Light')
  await picker.trigger('click')
  const rows = () => page.findAll('.model-menu button').map((button) => button.text())
  expect(rows()).toHaveLength(models.length)
  expect(page.findAll('.model-menu .heading').map((item) => item.text())).toEqual(['Smart tiers', 'Pinned models', 'Other models'])
  await page.get('.model-menu input').setValue('no such model')
  expect(page.get('.model-menu').text()).toContain('No models match this search.')
  await page.get('.model-menu input').setValue(' HEAVY')
  expect(rows()).toEqual(['Heavy'])
  await page.get('.model-menu input').trigger('keydown', { key: 'Enter' })
  expect(picker.text()).toBe('Heavy')
  page.unmount()
})

test('playground: a kind without a model asks for one, then runs', async () => {
  const { page } = await open('/playground/embedding')
  await page.findAll('form button').find((item) => item.text() === 'Choose model')!.trigger('click')
  await vi.waitFor(() => expect(page.findAll('.option')).toHaveLength(3))
  await page.findAll('.option')[0].trigger('click')
  await vi.waitFor(() => expect(page.find('form .primary').attributes('aria-label')).toBe('Run test'))
  await page.find('form').trigger('submit')
  await vi.waitFor(() => expect(page.find('.answer').text()).toContain('One vector of 1024 numbers.'), 3000)
  page.unmount()
})
