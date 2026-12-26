import { expect, test } from 'vitest'
import { open } from './testing'

test('every signed-in page renders the demo data without an error', async () => {
  const expected: Record<string, string> = {
    '/dashboard': 'Active cooldowns', '/dashboard/omniroute': 'Open in new tab', '/dashboard/openllm': 'Open openllm.sh',
    '/models': 'Smart tiers', '/benchmark': 'Providers and routes', '/benchmark/history': 'Past benchmarks',
    '/connections': 'FreeLLMAPI dashboard login', '/keys': 'New key', '/backups': 'Back up now',
  }
  for (const [path, text] of Object.entries(expected)) {
    const { page, errors } = await open(path)
    expect(page.text(), path).toContain(text)
    expect(errors, path).toEqual([])
    page.unmount()
  }
})
