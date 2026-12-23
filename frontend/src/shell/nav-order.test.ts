import {flushPromises, mount} from "@vue/test-utils"
import {beforeEach, expect, test} from "vitest"
import {createMemoryHistory, createRouter} from "vue-router"
import AppShell from "./AppShell.vue"

const KEY = "freerouter.sidebar.order"

beforeEach(() => {
  localStorage.clear()
  // jsdom has neither.
  HTMLElement.prototype.setPointerCapture = () => {}
  HTMLElement.prototype.animate = (() => {}) as never
})

async function shell() {
  const router = createRouter({history: createMemoryHistory(), routes: [{path: "/:page", component: {template: "<i />"}}]})
  await router.push("/dashboard")
  const page = mount(AppShell, {attachTo: document.body, global: {plugins: [router]}})
  const labels = () => page.findAll(".shell-rail a").map((link) => link.text())
  return {page, router, labels}
}

const at = (clientY: number) => ({clientY, button: 0, isPrimary: true, pointerId: 1})

test("dragging a page moves it, keeps the order and does not open the page", async () => {
  const {page, router, labels} = await shell()
  const models = page.findAll(".shell-rail a")[1]!
  await models.trigger("pointerdown", at(50))
  await models.trigger("pointermove", at(50 + 66))
  await models.trigger("pointerup", at(50 + 66))
  await models.trigger("click", {button: 0})
  await flushPromises()
  expect(labels().slice(0, 4)).toEqual(["Dashboard", "Routes", "Benchmark", "Models"])
  expect(router.currentRoute.value.path).toBe("/dashboard")
  expect(page.findAll(".shell-tabs a")[3]!.text()).toBe("Models")
  page.unmount()
  expect((await shell()).labels()[3]).toBe("Models")
})

test("a press without a move opens the page, and Escape cancels a drag", async () => {
  const {page, router, labels} = await shell()
  const before = labels()
  const models = page.findAll(".shell-rail a")[1]!
  await models.trigger("pointerdown", at(50))
  await models.trigger("pointermove", at(150))
  await models.trigger("keydown", {key: "Escape"})
  await models.trigger("pointerup", at(150))
  expect(labels()).toEqual(before)
  await new Promise((done) => setTimeout(done))
  await models.trigger("pointerdown", at(50))
  await models.trigger("pointerup", at(51))
  await models.trigger("click", {button: 0})
  await flushPromises()
  expect(router.currentRoute.value.path).toBe("/models")
})

test("Alt and arrow keys move a page; a saved order without a newer page still shows it", async () => {
  localStorage.setItem(KEY, "/keys,/gone,/dashboard,/keys")
  const {page, labels} = await shell()
  expect(labels()).toHaveLength(8)
  expect(labels()[0]).toBe("Keys")
  await page.findAll(".shell-rail a")[0]!.trigger("keydown", {key: "ArrowDown", altKey: true})
  expect(labels()[1]).toBe("Keys")
})
