'use client'

import { useState } from 'react'
import { cn } from '@/lib/utils'
import { formatDate, locationLine, SMART_LABELS, windowDates } from '@/lib/demo/cases'
import type { DemoCase, SmartKey } from '@/lib/demo/types'
import { DataTag, StatusBadge } from './badges'
import { TrendChart } from './trend-chart'

const SERIES: { key: 'score' | SmartKey; label: string }[] = [
  { key: 'score', label: 'Score' },
  { key: 'smart_5', label: '5' },
  { key: 'smart_197', label: '197' },
  { key: 'smart_198', label: '198' },
  { key: 'smart_199', label: '199' },
  { key: 'smart_194', label: '194' },
]

export function PanelSection({
  title,
  aside,
  children,
}: {
  title: string
  aside?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">{title}</h3>
        {aside}
      </div>
      {children}
    </section>
  )
}

function Field({ label, value, mono }: { label: string; value: React.ReactNode; mono?: boolean }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className={cn('text-sm', mono && 'font-mono text-[13px]')}>{value}</dd>
    </div>
  )
}

export function PanelOverview({ demoCase: c }: { demoCase: DemoCase }) {
  const [series, setSeries] = useState<'score' | SmartKey>(
    (c.contributors[0]?.feature.replace('_raw', '') as SmartKey) in SMART_LABELS
      ? (c.contributors[0].feature.replace('_raw', '') as SmartKey)
      : 'score',
  )
  const dates = windowDates(c.analysisDate)
  const pct = Math.round(c.score * 100)

  return (
    <div className="flex flex-col gap-7">
      <PanelSection title="Drive" aside={<DataTag kind="historical" />}>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
          <Field label="Serial" value={c.serial} mono />
          <Field label="Model" value={`${c.vendor} ${c.model}`} />
          <Field label="Capacity" value={c.capacity} />
          <Field label="Power-on hours" value={c.powerOnHours.toLocaleString('en-GB')} mono />
        </dl>
      </PanelSection>

      <PanelSection title="Asset location" aside={<DataTag kind="simulated" />}>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
          <Field label="Asset ID" value={c.asset.assetId} mono />
          <Field label="Datacenter" value={c.asset.datacenter.replace(' (simulated)', '')} />
          <Field label="Position" value={locationLine(c)} />
          <Field
            label="Storage system"
            value={c.asset.storageSystem ?? <span className="text-danger">Not recorded</span>}
          />
        </dl>
      </PanelSection>

      <PanelSection title="Model score" aside={<StatusBadge status={c.status} />}>
        <div className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4">
          <div className="flex items-baseline justify-between">
            <span className="font-mono text-3xl font-medium tabular-nums tracking-tight">{c.score.toFixed(2)}</span>
            <span className="text-xs text-muted-foreground">{formatDate(c.analysisDate)}</span>
          </div>
          <div
            className="relative h-1.5 rounded-full bg-stone"
            role="meter"
            aria-valuemin={0}
            aria-valuemax={1}
            aria-valuenow={c.score}
            aria-label="Model score"
          >
            <div className="h-full rounded-full bg-periwinkle" style={{ width: `${pct}%` }} />
            <div
              className="absolute -top-1 h-3.5 w-px bg-warning"
              style={{ left: `${c.threshold * 100}%` }}
              aria-hidden="true"
            />
          </div>
          <p className="text-xs leading-relaxed text-muted-foreground">
            Alert threshold {c.threshold.toFixed(2)}. This is an uncalibrated model score used to rank drives — not a
            probability of failure.
          </p>
        </div>
      </PanelSection>

      <PanelSection title="30-day trend">
        <div className="flex flex-col gap-4 rounded-xl border border-border bg-card p-4">
          <div role="radiogroup" aria-label="Series" className="flex flex-wrap gap-1">
            {SERIES.map((s) => (
              <button
                key={s.key}
                type="button"
                role="radio"
                aria-checked={series === s.key}
                onClick={() => setSeries(s.key)}
                className={cn(
                  'rounded-md px-2 py-1 font-mono text-[11px] transition-colors',
                  series === s.key ? 'bg-mist text-foreground' : 'text-muted-foreground hover:bg-stone',
                )}
              >
                {s.key === 'score' ? s.label : `SMART ${s.label}`}
              </button>
            ))}
          </div>
          <p className="text-sm font-medium">
            {series === 'score' ? 'Model score' : SMART_LABELS[series].name}
          </p>
          {series === 'score' ? (
            <TrendChart
              values={c.scoreHistory}
              dates={dates}
              label="Model score"
              threshold={c.threshold}
              decimals={2}
              fixedMax={1}
            />
          ) : (
            <TrendChart
              values={c.telemetry[series]}
              dates={dates}
              label={SMART_LABELS[series].name}
              unit={SMART_LABELS[series].unit === '°C' ? ' °C' : ''}
            />
          )}
        </div>
      </PanelSection>
    </div>
  )
}
