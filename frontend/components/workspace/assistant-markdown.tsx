'use client'
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

const heading = 'mb-2 mt-5 font-semibold leading-snug first:mt-0'
const components: Components = {
  p: ({ children }) => <p className="mb-3 whitespace-pre-wrap leading-relaxed last:mb-0">{children}</p>,
  h1: ({ children }) => <h3 className={`${heading} text-lg`}>{children}</h3>,
  h2: ({ children }) => <h3 className={`${heading} text-base`}>{children}</h3>,
  h3: ({ children }) => <h4 className={heading}>{children}</h4>,
  h4: ({ children }) => <h4 className={heading}>{children}</h4>,
  h5: ({ children }) => <h4 className={heading}>{children}</h4>,
  h6: ({ children }) => <h4 className={heading}>{children}</h4>,
  ul: ({ children }) => <ul className="mb-3 list-disc space-y-1 pl-5 last:mb-0">{children}</ul>,
  ol: ({ children, start }) => <ol start={start} className="mb-3 list-decimal space-y-1 pl-5 last:mb-0">{children}</ol>,
  li: ({ children }) => <li className="pl-1 leading-relaxed [&>p]:mb-1">{children}</li>,
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  blockquote: ({ children }) => <blockquote className="mb-3 border-l-2 border-border pl-4 text-muted-foreground">{children}</blockquote>,
  hr: () => <hr className="my-4 border-border" />,
  code: ({ children, className }) => <code className={`rounded bg-muted px-1 py-0.5 font-mono text-[0.9em] [overflow-wrap:anywhere] ${className || ''}`}>{children}</code>,
  pre: ({ children }) => <pre role="region" aria-label="Scrollable code block" tabIndex={0}
    className="mb-3 max-w-full overflow-x-auto rounded-lg border border-border bg-muted/50 p-3 text-sm focus-visible:outline-2 focus-visible:outline-ring [&_code]:block [&_code]:bg-transparent [&_code]:p-0 [&_code]:text-inherit [&_code]:[overflow-wrap:normal]">{children}</pre>,
  table: ({ children }) => <div role="region" aria-label="Scrollable answer table" tabIndex={0}
    className="mb-3 max-w-full overflow-x-auto rounded-lg border border-border focus-visible:outline-2 focus-visible:outline-ring">
    <table className="w-full min-w-[24rem] border-collapse text-left text-sm">{children}</table>
  </div>,
  th: ({ children, style }) => <th scope="col" style={style} className="min-w-[6rem] border-b border-border bg-muted/50 px-3 py-2 align-top font-semibold">{children}</th>,
  td: ({ children, style }) => <td style={style} className="min-w-[6rem] max-w-xs border-b border-border px-3 py-2 align-top [overflow-wrap:anywhere]">{children}</td>,
  a: ({ href, children }) => href && /^https?:\/\//i.test(href)
    ? <a href={href} target="_blank" rel="noopener noreferrer" className="workspace-action rounded underline underline-offset-2">{children}</a>
    : <span>{children}</span>,
  // Model output must not fetch remote images or execute raw HTML.
  img: ({ alt }) => alt ? <span className="text-muted-foreground">{alt}</span> : null,
}

export function AssistantMarkdown({ text }: { text: string }) {
  return <div className="min-w-0 max-w-full [overflow-wrap:anywhere]">
    <Markdown remarkPlugins={[remarkGfm]} skipHtml components={components}>{text}</Markdown>
  </div>
}
