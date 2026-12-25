import { createApp } from 'vue'
import App from './App.vue'
import { loadTransport, transportKey } from './api/api'
import { createAppRouter, sessionEnded } from './router'
import '@fontsource-variable/inter'
import './styles/index.css'
import { trackKeyboard } from './ui/keyboard'
import { trackPlaceholders } from './ui/placeholders'
import { trackPressFocus } from './ui/press-focus'
import { trackSheetDrag } from './ui/sheet-drag'
import { trackTheme } from './ui/theme'

// The server sends a relative <base>, which would move with the address, so it is made absolute once.
// `pnpm dev` sends none, and its app root is "/".
let tag = document.querySelector('base')
if (!tag) {
  tag = document.createElement('base')
  tag.setAttribute('href', import.meta.env.DEV ? '/' : './')
  document.head.prepend(tag)
}
tag.href = tag.href
const root = new URL(document.baseURI).pathname

async function start() {
  let ended = () => {}
  const api = await loadTransport(() => ended())
  const router = createAppRouter(api, root)
  ended = () => sessionEnded(router)
  createApp(App).provide(transportKey, api).use(router).mount('#app')
}

trackTheme()
trackPressFocus()
trackPlaceholders()
trackKeyboard()
trackSheetDrag()
void start()
