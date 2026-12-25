import {mount} from "@vue/test-utils"
import {afterEach, expect, test} from "vitest"
import {nextTick} from "vue"
import {createMemoryHistory, createRouter} from "vue-router"
import {portrait} from "../ui/portrait"
import AppShell from "./AppShell.vue"

afterEach(() => { portrait.value = false })

test("a tall window shows the icon rail and keeps the saved sidebar choice", async () => {
  localStorage.clear()
  localStorage.setItem("freerouter.sidebar", "expanded")
  const router = createRouter({history: createMemoryHistory(), routes: [{path: "/:page", component: {template: "<i />"}}]})
  await router.push("/dashboard")
  const page = mount(AppShell, {global: {plugins: [router]}})
  expect(page.classes()).not.toContain("collapsed")
  portrait.value = true
  await nextTick()
  expect(page.classes()).toContain("collapsed")
  portrait.value = false
  await nextTick()
  expect(page.classes()).not.toContain("collapsed")
  expect(localStorage.getItem("freerouter.sidebar")).toBe("expanded")
  page.unmount()
})
