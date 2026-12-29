export interface Setup { protocol: string, file: string, json: string }

const KEY = 'YOUR_CLIENT_KEY'
const TIERS = { light: 'Light', standard: 'Standard', heavy: 'Heavy', extreme: 'Extreme' }

function openCode(npm: string, root: string) {
  return {
    $schema: 'https://opencode.ai/config.json',
    model: 'freerouter/heavy',
    provider: {
      freerouter: {
        npm,
        name: 'FreeRouter',
        options: { baseURL: `${root}/v1`, apiKey: KEY },
        models: Object.fromEntries(Object.entries(TIERS).map(([id, name]) => [id, { name }])),
      },
    },
  }
}

/** Ready-made JSON settings for each API that FreeRouter speaks at `root`. */
export function setups(root: string): Setup[] {
  const make = (protocol: string, file: string, value: object) => ({ protocol, file, json: JSON.stringify(value, null, 2) })
  return [
    make('Anthropic Messages', 'Claude Code: ~/.claude/settings.json', {
      env: {
        ANTHROPIC_BASE_URL: root,
        ANTHROPIC_AUTH_TOKEN: KEY,
        ANTHROPIC_MODEL: 'heavy',
        ANTHROPIC_DEFAULT_OPUS_MODEL: 'extreme',
        ANTHROPIC_DEFAULT_SONNET_MODEL: 'heavy',
        ANTHROPIC_DEFAULT_HAIKU_MODEL: 'light',
      },
    }),
    make('OpenAI Chat Completions', 'OpenCode: opencode.json', openCode('@ai-sdk/openai-compatible', root)),
    make('OpenAI Responses', 'OpenCode: opencode.json', openCode('@ai-sdk/openai', root)),
  ]
}
