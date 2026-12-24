export type ListKind = 'models' | 'clients' | 'fastest' | 'slowest' | 'failing' | 'tokens'

const TIMED = 'First token. Models with 3 answers or more.'

/** The ranked lists of the Analysis page. `path` is the page with every row, `from` the section with the first ones. */
export const LISTS: Record<ListKind, { title: string; icon: string; measure: string; note?: string; path: string; from: string }> = {
  models: { title: 'Requested models', icon: 'models', measure: 'Requests', path: '/analysis/requested-models', from: '/analysis' },
  clients: { title: 'Client keys', icon: 'keys', measure: 'Requests', path: '/analysis/client-keys', from: '/analysis' },
  fastest: { title: 'Fastest models', icon: 'models', measure: 'First token', note: TIMED, path: '/analysis/fastest-models', from: '/analysis/speed' },
  slowest: { title: 'Slowest models', icon: 'models', measure: 'First token', note: TIMED, path: '/analysis/slowest-models', from: '/analysis/speed' },
  failing: { title: 'Models that fail most', icon: 'models', measure: 'Failed tries', note: 'Failed tries.', path: '/analysis/failing-models', from: '/analysis/reliability' },
  tokens: { title: 'Tokens by model', icon: 'models', measure: 'Tokens', path: '/analysis/token-models', from: '/analysis/tokens' },
}
