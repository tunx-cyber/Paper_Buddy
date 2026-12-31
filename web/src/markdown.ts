import { marked } from 'marked'
import katex from 'katex'

interface MathSpan {
  tex: string
  display: boolean
}

const PLACEHOLDER_RE = /PBXMATHPLACEHOLDER(\d+)END/g

/**
 * 渲染 Markdown，并把其中的 LaTeX 公式（$...$ / $$...$$ / \(...\) / \[...\]）用 KaTeX 渲染。
 * 流式输出时可能是不完整文本，无法解析的公式会降级显示原文。
 */
export function renderMarkdown(src: string): string {
  const spans: MathSpan[] = []
  const store = (tex: string, display: boolean): string => {
    spans.push({ tex, display })
    return `PBXMATHPLACEHOLDER${spans.length - 1}END`
  }

  let text = src || ''
  // 独立公式
  text = text.replace(/\$\$([\s\S]+?)\$\$/g, (_, t: string) => store(t, true))
  text = text.replace(/\\\[([\s\S]+?)\\\]/g, (_, t: string) => store(t, true))
  // 行内公式
  text = text.replace(/\\\(([\s\S]+?)\\\)/g, (_, t: string) => store(t, false))
  text = text.replace(
    /(^|[^$\\])\$([^$\n]+?)\$(?!\$)/g,
    (_, pre: string, t: string) => pre + store(t, false),
  )

  const html = marked.parse(text, { gfm: true, breaks: false, async: false }) as string
  return html.replace(PLACEHOLDER_RE, (_, i: string) => {
    const s = spans[Number(i)]
    if (!s) return ''
    try {
      return katex.renderToString(s.tex, {
        displayMode: s.display,
        throwOnError: false,
        output: 'html',
      })
    } catch {
      return s.display ? `$$${s.tex}$$` : `$${s.tex}$`
    }
  })
}
