/** `key` prefixes what the app saves in the browser. */
export const APP = { name: 'FreeRouter', key: 'freerouter' }

export const HOME = '/dashboard'

/** Phones show the first four in the bottom bar with the home page in the middle, the others on the More page. */
export const NAV = [
  { to: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
  { to: '/playground', label: 'Playground', icon: 'playground' },
  { to: '/models', label: 'Models', icon: 'models' },
  { to: '/routes', label: 'Routes', icon: 'routes' },
  { to: '/media', label: 'Media', icon: 'media' },
  { to: '/benchmark', label: 'Benchmark', icon: 'benchmark' },
  { to: '/analysis', label: 'Analysis', icon: 'analysis' },
  { to: '/sessions', label: 'Sessions', icon: 'clock' },
  { to: '/connections', label: 'Connections', icon: 'connections' },
  { to: '/keys', label: 'Keys', icon: 'keys' },
  { to: '/backups', label: 'Backups', icon: 'backup' },
]
