'use client'

import { useId, useState } from 'react'
import { formatDate } from '@/lib/demo/cases'

interface TrendChartProps {
  values: number[]
  dates: string[]
  label: string
  unit?: string
  threshold?: number
  decimals?: number
  height?: number
  fixedMax?: number
}

export function TrendChart({
  values,
  dates,
  label,
  unit = '',
  threshold,
  decimals = 0,
  height = 132,
  fixedMax,
}: TrendChartProps) {
  const [hover, setHover] = useState<number | null>(null)
  const gradientId = useId()
  const width = 340
  const padX = 4
  const padTop = 12
  const padBottom = 8
  const min = Math.min(0, ...values)
  const rawMax = fixedMax ?? Math.max(...values, threshold ?? 0)
  const max = rawMax === min ? min + 1 : rawMax * (fixedMax ? 1 : 1.12)
  const x = (i: number) => padX + (i / (values.length - 1)) * (width - padX * 2)
  const y = (v: number) => padTop + (1 - (v - min) / (max - min)) * (height - padTop - padBottom)
  const line = values.map((v, i) => `${i === 0 ? 'M' : 'L'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
  const area = `${line} L${x(values.length - 1)},${height - padBottom} L${x(0)},${height - padBottom} Z`
  const active = hover ?? values.length - 1
  const fmt = (v: number) => `${v.toFixed(decimals)}${unit}`

  return (
    <figure className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between gap-2 text-xs">
        <span className="text-muted-foreground">{formatDate(dates[active])}</span>
        <span className="font-mono text-sm font-medium tabular-nums text-foreground">{fmt(values[active])}</span>
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="h-auto w-full touch-none overflow-visible"
        role="img"
        aria-label={`${label}: ${fmt(values[0])} on ${formatDate(dates[0])} to ${fmt(values[values.length - 1])} on ${formatDate(dates[dates.length - 1])}`}
        onPointerMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect()
          const rel = (e.clientX - rect.left) / rect.width
          setHover(Math.max(0, Math.min(values.length - 1, Math.round(rel * (values.length - 1)))))
        }}
        onPointerLeave={() => setHover(null)}
      >
        <defs>
          <linearGradient id={gradientId} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="#747DB5" stopOpacity="0.16" />
            <stop offset="100%" stopColor="#747DB5" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0.25, 0.5, 0.75].map((t) => (
          <line
            key={t}
            x1={padX}
            x2={width - padX}
            y1={padTop + t * (height - padTop - padBottom)}
            y2={padTop + t * (height - padTop - padBottom)}
            stroke="#E1E2E5"
            strokeDasharray="2 4"
          />
        ))}
        <line x1={padX} x2={width - padX} y1={height - padBottom} y2={height - padBottom} stroke="#E1E2E5" />
        {threshold !== undefined && (
          <g>
            <line
              x1={padX}
              x2={width - padX}
              y1={y(threshold)}
              y2={y(threshold)}
              stroke="#B7791F"
              strokeOpacity="0.7"
              strokeDasharray="4 3"
            />
            <text x={width - padX} y={y(threshold) - 4} textAnchor="end" fontSize="10" fill="#8A5A12">
              threshold {threshold.toFixed(2)}
            </text>
          </g>
        )}
        <path d={area} fill={`url(#${gradientId})`} />
        <path d={line} fill="none" stroke="#747DB5" strokeWidth="1.75" strokeLinejoin="round" strokeLinecap="round" />
        <line
          x1={x(active)}
          x2={x(active)}
          y1={padTop}
          y2={height - padBottom}
          stroke="#303744"
          strokeOpacity={hover === null ? 0 : 0.15}
        />
        <circle cx={x(active)} cy={y(values[active])} r="3.5" fill="#fff" stroke="#565F9C" strokeWidth="1.75" />
      </svg>
      <figcaption className="flex justify-between font-mono text-[10px] text-muted-foreground">
        <span>{formatDate(dates[0])}</span>
        <span>{formatDate(dates[dates.length - 1])}</span>
      </figcaption>
    </figure>
  )
}
