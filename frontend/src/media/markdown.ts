import MarkdownIt from 'markdown-it'

export interface MarkdownPart { html?: string; code?: string }

// html: false escapes the tags a model writes; markdown-it also refuses javascript: links.
const markdown = new MarkdownIt({ html: false, breaks: true })
const { rules } = markdown.renderer

rules.link_open = (tokens, index, options, _env, self) => {
  tokens[index].attrSet('target', '_blank')
  tokens[index].attrSet('rel', 'noopener noreferrer')
  return self.renderToken(tokens, index, options)
}
// The description only: an image address from a model is never fetched.
rules.image = (tokens, index, options, env, self) =>
  markdown.utils.escapeHtml(self.renderInlineAsText(tokens[index].children ?? [], options, env))
rules.table_open = () => '<div class="table" tabindex="0" role="region" aria-label="Table"><table>'
rules.table_close = () => '</table></div>'
// Below the headings of the page.
rules.heading_open = rules.heading_close = (tokens, index, options, _env, self) => {
  tokens[index].tag = tokens[index].tag === 'h1' || tokens[index].tag === 'h2' ? 'h5' : 'h6'
  return self.renderToken(tokens, index, options)
}

/** Safe HTML, with each code block apart so that it can have a copy button. */
export function markdownParts(text: string): MarkdownPart[] {
  const env = {}
  const parts: MarkdownPart[] = []
  let from = 0
  const tokens = markdown.parse(text, env)
  const prose = (to: number) => {
    if (to > from) parts.push({ html: markdown.renderer.render(tokens.slice(from, to), markdown.options, env) })
    from = to + 1
  }
  tokens.forEach((token, index) => {
    if (token.level || (token.type !== 'fence' && token.type !== 'code_block')) return
    prose(index)
    parts.push({ code: token.content.replace(/\n$/, '') })
  })
  prose(tokens.length)
  return parts
}
