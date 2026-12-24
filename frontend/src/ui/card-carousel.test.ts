import { mount } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import CardCarousel from './CardCarousel.vue'

const WIDTH = 300
test('the row starts in the middle set, the timer moves it on, and it comes back to the middle set at the end', async () => {
  vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'performance', 'setTimeout', 'clearTimeout'] })
  vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(WIDTH)
  const page = mount(CardCarousel, { props: { label: 'Test', items: ['a', 'b', 'c'] }, slots: { default: '<template #default="{ item }">{{ item }}</template>' } })
  const track = page.get('.track')
  const live = () => page.findAll('.slide').findIndex((slide) => slide.attributes('inert') === undefined)
  await page.vm.$nextTick()
  expect(live()).toBe(3)

  const seen: number[] = []
  for (let turn = 0; turn < 3; turn++) {
    await page.get('.dots b').trigger('animationend')
    vi.advanceTimersByTime(700)
    await track.trigger('scroll')
    vi.advanceTimersByTime(200)
    await page.vm.$nextTick()
    seen.push(live())
  }
  expect(seen).toEqual([4, 5, 3])

  await track.trigger('touchstart')
  expect(page.classes()).toContain('resting')
  await track.trigger('touchend')
  expect(page.classes()).not.toContain('resting')
  await page.get('[aria-label=Pause]').trigger('click')
  expect(page.classes()).toContain('resting')
  page.unmount()
  vi.restoreAllMocks()
  vi.useRealTimers()
})
