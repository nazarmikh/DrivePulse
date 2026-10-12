import { Fragment } from 'react'

export function Citation({
  index,
  label,
  onClick,
}: {
  index: number
  label: string
  onClick: () => void
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="mx-0.5 inline-flex h-[18px] min-w-[18px] -translate-y-px items-center justify-center rounded-[5px] bg-mist px-1 align-middle font-mono text-[10.5px] font-medium text-[#3d4a57] transition-colors hover:bg-[#cdd9e2] focus-visible:outline-2 focus-visible:outline-ring"
      aria-label={`Source ${index}: ${label}`}
      title={label}
    >
      {index}
    </button>
  )
}

export function RichText({
  text,
  sources,
  sourceTitle,
  onCite,
}: {
  text: string
  sources: string[]
  sourceTitle: (id: string) => string
  onCite: (id: string) => void
}) {
  const parts = text.split(/(\*\*[^*]+\*\*|\[\[[^\]]+\]\])/g).filter(Boolean)
  return (
    <>
      {parts.map((part, i) => {
        if (part.startsWith('**')) {
          return (
            <strong key={i} className="font-semibold text-foreground">
              {part.slice(2, -2)}
            </strong>
          )
        }
        if (part.startsWith('[[')) {
          const id = part.slice(2, -2)
          return (
            <Citation
              key={i}
              index={sources.indexOf(id) + 1}
              label={sourceTitle(id)}
              onClick={() => onCite(id)}
            />
          )
        }
        return <Fragment key={i}>{part.replace(/\s+$/, (m) => (parts[i + 1]?.startsWith('[[') ? '' : m))}</Fragment>
      })}
    </>
  )
}
