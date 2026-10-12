'use client'

import { useEffect, useRef } from 'react'
import { cn } from '@/lib/utils'
import { getSource, SOURCE_KIND_META } from '@/lib/demo/sources'
import type { DemoCase, Source } from '@/lib/demo/types'
import { PanelSection } from './panel-overview'

const GROUPS: { title: string; kinds: Source['kind'][] }[] = [
  { title: 'Telemetry and model', kinds: ['telemetry', 'model'] },
  { title: 'Simulated records', kinds: ['record'] },
  { title: 'Reference documents', kinds: ['doc'] },
]

export function PanelEvidence({
  demoCase,
  sourceIds,
  highlighted,
}: {
  demoCase: DemoCase
  sourceIds: string[]
  highlighted: string | null
}) {
  const refs = useRef<Record<string, HTMLLIElement | null>>({})
  const sources = sourceIds.map((id) => getSource(id, demoCase))
  const maxShap = Math.max(...demoCase.contributors.map((c) => Math.abs(c.value)))

  useEffect(() => {
    if (highlighted) refs.current[highlighted]?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [highlighted])

  return (
    <div className="flex flex-col gap-7">
      <PanelSection title="What the model relied on">
        <div className="rounded-xl border border-border bg-card p-4">
          <ul className="flex flex-col gap-3">
            {demoCase.contributors.map((c) => {
              const positive = c.value >= 0
              const width = `${(Math.abs(c.value) / maxShap) * 50}%`
              return (
                <li key={c.feature} className="flex flex-col gap-1.5">
                  <div className="flex items-baseline justify-between gap-2 text-sm">
                    <span>
                      {c.label} <span className="font-mono text-xs text-muted-foreground">= {c.observed}</span>
                    </span>
                    <span className={cn('font-mono text-xs tabular-nums', positive ? 'text-foreground' : 'text-muted-foreground')}>
                      {positive ? '+' : '−'}
                      {Math.abs(c.value).toFixed(2)}
                    </span>
                  </div>
                  <div className="relative h-1.5 rounded-full bg-stone" aria-hidden="true">
                    <div className="absolute top-[-2px] left-1/2 h-2.5 w-px bg-border" />
                    <div
                      className={cn('absolute h-full rounded-full', positive ? 'left-1/2 bg-periwinkle' : 'right-1/2 bg-[#B9BFD9]')}
                      style={{ width }}
                    />
                  </div>
                </li>
              )
            })}
          </ul>
          <p className="mt-4 border-t border-border pt-3 text-xs leading-relaxed text-muted-foreground">
            SHAP values from baseline {demoCase.baseValue.toFixed(2)} to score {demoCase.score.toFixed(2)}. Positive
            values pushed the score up. They explain the model, not a confirmed physical cause.
          </p>
        </div>
      </PanelSection>

      {GROUPS.map((g) => {
        const items = sources.filter((s) => g.kinds.includes(s.kind))
        if (items.length === 0) return null
        return (
          <PanelSection key={g.title} title={g.title}>
            <ul className="flex flex-col gap-2">
              {items.map((s) => (
                <li
                  key={s.id}
                  ref={(el) => {
                    refs.current[s.id] = el
                  }}
                  className={cn(
                    'rounded-xl border bg-card p-3.5 transition-[border-color,box-shadow] duration-500',
                    highlighted === s.id ? 'border-periwinkle shadow-[0_0_0_3px_rgba(116,125,181,0.18)]' : 'border-border',
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-medium">{s.title}</p>
                    <span
                      className={cn(
                        'shrink-0 rounded-md px-1.5 py-px text-[10.5px] font-medium',
                        SOURCE_KIND_META[s.kind].className,
                      )}
                    >
                      {SOURCE_KIND_META[s.kind].label}
                    </span>
                  </div>
                  <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">{s.meta}</p>
                  <p className="mt-2 text-[13px] leading-relaxed text-foreground/85">{s.excerpt}</p>
                </li>
              ))}
            </ul>
          </PanelSection>
        )
      })}
    </div>
  )
}
