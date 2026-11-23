import { FileText } from 'lucide-react'
import { LogoMark } from '@/components/brand/logo'

export function HeroPreview() {
  return (
    <figure
      aria-label="Illustrative comparison of selected historical drives"
      className="relative min-w-0 w-full"
    >
      <div
        aria-hidden="true"
        className="absolute -inset-4 sm:-inset-6 -z-10 rounded-[2rem] bg-[radial-gradient(60%_60%_at_70%_30%,var(--lavender),transparent_70%),radial-gradient(50%_50%_at_20%_80%,var(--mist),transparent_70%)]"
      />
      <div
        aria-hidden="true"
        className="overflow-hidden rounded-2xl border border-border bg-background shadow-[0_1px_2px_rgb(48_55_68/0.04),0_24px_48px_-24px_rgb(48_55_68/0.22)] select-none"
      >
        <div className="flex items-center gap-2 border-b border-border bg-card px-4 py-2.5">
          <div className="flex gap-1.5">
            <span className="size-2.5 rounded-full bg-border" />
            <span className="size-2.5 rounded-full bg-border" />
            <span className="size-2.5 rounded-full bg-border" />
          </div>
          <p className="ml-2 truncate text-[11px] text-muted-foreground">Historical evidence · 15 May 2026</p>
          <span className="ml-auto hidden rounded border border-mist bg-mist/60 px-1.5 text-[10px] font-medium sm:inline">Illustration</span>
        </div>
        <div className="flex flex-col gap-4 p-4 sm:p-5">
          <div className="flex flex-wrap gap-1.5 text-[10.5px] text-muted-foreground">
            <span className="rounded-md border border-border bg-card px-2 py-1">Toshiba MG07ACA14TA</span>
            <span className="rounded-md border border-border bg-card px-2 py-1">Toshiba MG08ACA16TA</span>
          </div>
          <p className="self-end rounded-2xl rounded-br-md bg-secondary px-3 py-2 text-[12.5px]">Compare the selected warnings and their supporting evidence.</p>
          <div className="flex gap-2.5">
            <LogoMark className="mt-0.5 size-5 shrink-0" />
            <div className="flex min-w-0 flex-col gap-2.5 text-[12.5px] leading-relaxed">
              <p className="self-start rounded-md border border-border bg-card px-2 py-1 text-[10.5px] text-muted-foreground">Illustrative scripted response</p>
              <p>Model flags mark threshold crossings, not confirmed failures. Compare each saved prediction with its own feature snapshot and date.</p>
              <div className="overflow-hidden rounded-lg border border-border bg-card">
                {[
                  ['Predictions', 'Uncalibrated model outputs'],
                  ['SMART history', 'Gaps and missing values preserved'],
                  ['Stored SHAP', 'Raw log-odds, when available'],
                ].map(([label, detail]) => (
                  <div key={label} className="flex flex-wrap justify-between gap-x-3 border-b border-border px-3 py-1.5 text-[11.5px] last:border-0">
                    <span>{label}</span><span className="text-muted-foreground">{detail}</span>
                  </div>
                ))}
              </div>
              <p className="rounded-lg border border-lavender bg-lavender/50 px-3 py-2 text-[11.5px]">This illustration uses scripted text. The workspace also supports an explicitly configured live agent with stored evidence and reviewed references.</p>
              <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground"><FileText className="size-3.5 shrink-0" />Source inspection ties an answer to the exact saved record.</p>
            </div>
          </div>
        </div>
      </div>
      <figcaption className="mt-4 text-center text-xs text-muted-foreground">Non-interactive comparison illustration; no individual drive records or measurements are shown.</figcaption>
    </figure>
  )
}
