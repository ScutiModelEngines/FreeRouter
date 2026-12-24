import {flushPromises, mount} from "@vue/test-utils"
import {beforeEach, expect, test} from "vitest"
import {h} from "vue"
import {createMemoryHistory, createRouter, RouterView} from "vue-router"
import {NAV} from "../app.config"
import {narrow} from "../ui/narrow"
import AppShell from "./AppShell.vue"
import PhoneHead from "./PhoneHead.vue"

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
  const models = page.findAll(".shell-rail a")[2]!
  await models.trigger("pointerdown", at(50))
  await models.trigger("pointermove", at(50 + 66))
  await models.trigger("pointerup", at(50 + 66))
  await models.trigger("click", {button: 0})
  await flushPromises()
  expect(labels().slice(0, 4)).toEqual(["Dashboard", "Playground", "Routes", "Media"])
  expect(router.currentRoute.value.path).toBe("/dashboard")
  expect(page.findAll(".shell-tabs a")[3]!.text()).toBe("Media")
  page.unmount()
  expect((await shell()).labels()[4]).toBe("Models")
})

test("a press without a move opens the page, and Escape cancels a drag", async () => {
  const {page, router, labels} = await shell()
  const before = labels()
  const models = page.findAll(".shell-rail a")[2]!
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
  expect(labels()).toHaveLength(10)
  expect(labels()[0]).toBe("Keys")
  await page.findAll(".shell-rail a")[0]!.trigger("keydown", {key: "ArrowDown", altKey: true})
  expect(labels()[1]).toBe("Keys")
})

test("the theme button sits above Sign out", async () => {
  const {page} = await shell()
  expect(page.findAll(".shell-rail button").map((button) => button.text())).toEqual(["Use dark mode", "Sign out"])
  await page.get(".shell-rail button").trigger("click")
  expect(page.get(".shell-rail button").text()).toBe("Use light mode")
  expect(page.find(".shell-head .icon-button").exists()).toBe(false)
})

test("on phones the bar has four pages and More, and a page from More leads back to it", async () => {
  const {page, router} = await shell()
  const current = () => page.get(".shell-tabs [aria-current=page]").text()
  expect(page.findAll(".shell-tabs a").map((link) => link.text())).toEqual([1, 2, 0, 3].map((index) => NAV[index]!.label).concat("More"))
  expect([current(), page.get(".shell-page").text(), page.find(".shell-back").exists()]).toEqual(["Dashboard", "Dashboard", false])
  await router.push("/analysis")
  expect([current(), page.get(".shell-page").text()]).toEqual(["More", "Analysis"])
  expect(page.get(".shell-back").attributes("href")).toBe("/more")
})

test("More pressed on the More page returns to the page before it", async () => {
  const {page, router} = await shell()
  const pressMore = async () => { await page.findAll(".shell-tabs a")[4]!.trigger("click", {button: 0}); await flushPromises(); return router.currentRoute.value.fullPath }
  await router.push("/media?page=2")
  expect(await pressMore()).toBe("/more")
  expect(await pressMore()).toBe("/media?page=2")
  await router.push("/analysis")
  expect(await pressMore()).toBe("/more")
  expect(await pressMore()).toBe("/analysis")
  page.unmount()

  // Opened straight on More, there is no page before it.
  const fresh = createRouter({history: createMemoryHistory(), routes: [{path: "/:page", component: {template: "<i />"}}]})
  await fresh.push("/more")
  expect(mount(AppShell, {global: {plugins: [fresh]}}).findAll(".shell-tabs a")[4]!.attributes("href")).toBe("/dashboard")
})

test("on phones pages slide towards the side of their tab, and pages from More come in from the right", async () => {
  const slides: string[] = []
  document.startViewTransition = ((update: () => Promise<void>) => {
    slides.push(document.documentElement.dataset.slide!)
    const finished = update()
    return {ready: Promise.resolve(), finished}
  }) as never
  narrow.value = true
  try {
    const component = {template: "<i />"}
    const paths = [...NAV.map((item) => `${item.to}/:view?`), "/more", "/lost"]
    const router = createRouter({history: createMemoryHistory(), routes: paths.map((path) => ({path, component}))})
    await router.push("/dashboard")
    const page = mount(AppShell, {global: {plugins: [router]}})
    const to = async (path: string) => { slides.length = 0; await router.push(path); return slides[0] }
    const at = () => page.get<HTMLElement>(".shell-tabs").element.style.getPropertyValue("--tab")
    expect([await to("/routes"), at()]).toEqual(["next", "3"])
    expect([await to("/models"), at()]).toEqual(["back", "1"])
    expect([await to("/more"), at()]).toEqual(["next", "4"])
    expect([await to("/analysis"), at()]).toEqual(["next", "4"])
    expect(await to("/analysis/speed")).toBeUndefined()
    expect(await to("/more")).toBe("back")
    expect([await to("/routes"), at()]).toEqual(["back", "3"])
    expect(await to("/lost")).toBeUndefined()
    await to("/models")
    narrow.value = false
    expect([await to("/routes"), router.currentRoute.value.path]).toEqual([undefined, "/routes"])
    await flushPromises()
    expect(document.documentElement.dataset.slide).toBeUndefined()
    page.unmount()
  } finally {
    narrow.value = false
    delete (document as {startViewTransition?: unknown}).startViewTransition
  }
})

test("another page starts at its top, another view of the same page keeps its place", async () => {
  const component = {template: "<i />"}
  const router = createRouter({history: createMemoryHistory(), routes: [{path: "/media/:view?", component}, {path: "/models", component}]})
  await router.push("/media")
  const page = mount(AppShell, {global: {plugins: [router]}})
  const view = page.get(".shell-view").element
  view.scrollTop = 300
  await router.push("/media/other")
  await flushPromises()
  expect(view.scrollTop).toBe(300)
  await router.push("/models")
  await flushPromises()
  expect(view.scrollTop).toBe(0)
})

test("a page puts its title, back arrow and buttons in the phone header, and takes them away again", async () => {
  const detail = {render: () => h(PhoneHead, {title: "Run 1", back: "/sessions"}, () => h("button", "Refresh"))}
  const router = createRouter({history: createMemoryHistory(), routes: [{path: "/sessions/1", component: detail}, {path: "/:page", component: {template: "<i />"}}]})
  await router.push("/sessions/1")
  const page = mount(() => h(AppShell, null, () => h(RouterView)), {attachTo: document.body, global: {plugins: [router]}})
  await flushPromises()
  const head = page.get(".shell-mhead")
  expect(head.get(".shell-page").text()).toBe("Run 1")
  expect(head.get(".shell-back").attributes("href")).toBe("/sessions")
  expect(head.get(".shell-actions").text()).toBe("Refresh")
  await router.push("/routes")
  await flushPromises()
  expect(head.text()).toBe("Routes")
  expect(head.find(".shell-back").exists()).toBe(false)
})
