import { ref } from 'vue'

const query = globalThis.matchMedia?.('(min-width: 768px) and (orientation: portrait)')

/** A PC window taller than wide. CSS uses the same query. */
export const portrait = ref(!!query?.matches)
query?.addEventListener('change', ({ matches }) => { portrait.value = matches })
