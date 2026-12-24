import {shallowReactive} from "vue"
import type {InjectionKey, Ref} from "vue"

export const BAR_PAGES = 4
export const MORE = "/more"

export const phoneHead = shallowReactive<{title?: string; back?: string; actions?: HTMLElement}>({})

export const signOutKey: InjectionKey<{leaving: Readonly<Ref<boolean | undefined>>; signOut: () => void}> = Symbol("sign-out")
