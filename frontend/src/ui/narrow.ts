import { ref } from 'vue'

const query = globalThis.matchMedia?.('(max-width: 767px)')

/** Same width as styles/phone.css. For what CSS alone cannot change. */
export const narrow = ref(!!query?.matches)
query?.addEventListener('change', ({ matches }) => { narrow.value = matches })
