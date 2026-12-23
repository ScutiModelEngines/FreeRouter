import { expect, test } from 'vitest'
import { markdownParts } from './markdown'

test('an answer becomes text and code blocks, also while a block is still open', () => {
  expect(markdownParts('**Hi**\n\n- one\n\n```py\na < 1\n```\nend')).toEqual([
    { html: '<p><strong>Hi</strong></p>\n<ul>\n<li>one</li>\n</ul>\n' }, { code: 'a < 1' }, { html: '<p>end</p>\n' }])
  expect(markdownParts('```\nx')).toEqual([{ code: 'x' }])
})

test('nothing a model writes becomes live HTML, a script link or a fetched image', () => {
  const html = markdownParts('<img src=x onerror=alert(1)>\n\n[a](javascript:alert(1)) ![pic "<b>](https://x.invalid/p.png)\n\n[ok](https://x.invalid)')
    .map((part) => part.html).join('')
  const page = document.createElement('div')
  page.innerHTML = html
  expect(page.querySelectorAll('img, script, b')).toHaveLength(0)
  const links = [...page.querySelectorAll('a')]
  expect(links.map((link) => [link.getAttribute('href'), link.rel])).toEqual([['https://x.invalid', 'noopener noreferrer']])
})
