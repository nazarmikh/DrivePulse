import { Check, ChevronDown, FileText } from 'lucide-react'
import { LogoMark } from '@/components/brand/logo'

function Cite({ n }: { n: number }) {
  return (
    <span className="mx-0.5 inline-flex size-4 items-center justify-center rounded bg-mist align-[1px] font-mono text-[9px] font-medium text-foreground/80">
      {n}
    </span>
  )
}

function TicketRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <p className="text-[10px] font-medium tracking-wide text-muted-foreground uppercase">{label}</p>
      <div className="text-[12px] leading-relaxed">{children}</div>
    </div>
  )
}

export function HeroPreview() {
  return (
    <figure
      aria-label="Non-interactive concept illustration of a conversation and draft"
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
          <p className="ml-2 truncate text-[11px] text-muted-foreground">
            <span className="font-mono text-foreground/80">ZJV2K7Q1</span> · Seagate ST12000NM0008 · Analysed 14 Mar 2023
          </p>
          <span className="ml-auto hidden rounded border border-mist bg-mist/60 px-1.5 text-[10px] font-medium sm:inline">
            Historical demo
          </span>
        </div>

        <div className="grid sm:grid-cols-[1fr_15rem]">
          <div className="flex flex-col gap-4 p-4 sm:p-5">
            <p className="self-end rounded-2xl rounded-br-md bg-secondary px-3 py-2 text-[12.5px]">
              Explain this drive&apos;s warning.
            </p>
            <div className="flex gap-2.5">
              <LogoMark className="mt-0.5 size-5 shrink-0" />
              <div className="flex min-w-0 flex-col gap-2.5 text-[12.5px] leading-relaxed">
                <div className="flex items-center gap-1.5 self-start rounded-md border border-border bg-card px-2 py-1 text-[10.5px] text-muted-foreground">
                  <Check className="size-3 text-ok" />
                  Used 3 tools
                  <ChevronDown className="size-3" />
                </div>
                <p>
                  The model score is <span className="font-mono">0.82</span>, above the alert threshold of 0.60
                  <Cite n={1} />. Pending sectors rose from 0 to 24 over the last nine days
                  <Cite n={2} />.
                </p>
                <div className="overflow-hidden rounded-lg border border-border bg-card">
                  {[
                    ['Current pending sectors', '0 → 24'],
                    ['Reallocated sectors', '8 → 16'],
                    ['Temperature', '34 °C'],
                  ].map(([k, v]) => (
                    <div key={k} className="flex justify-between border-b border-border px-3 py-1.5 text-[11.5px] last:border-0">
                      <span className="text-muted-foreground">{k}</span>
                      <span className="font-mono">{v}</span>
                    </div>
                  ))}
                </div>
                <div className="rounded-lg border border-lavender bg-lavender/50 px-3 py-2">
                  <p className="text-[11.5px] font-medium">Which storage system is this drive installed in?</p>
                  <p className="text-[11px] text-muted-foreground">The asset record doesn&apos;t say, so I won&apos;t guess.</p>
                  <div className="mt-2 flex gap-1.5">
                    <span className="rounded-md border border-border bg-card px-2 py-0.5 text-[10.5px]">Storage Pod 6.0</span>
                    <span className="rounded-md border border-border bg-card px-2 py-0.5 text-[10.5px]">Storage Pod 5.0</span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="hidden flex-col gap-3.5 border-l border-border bg-card p-4 sm:flex">
            <div className="flex items-center gap-1.5">
              <FileText className="size-3.5 text-primary" />
              <p className="text-[12px] font-semibold">Ticket</p>
              <span className="ml-auto rounded bg-warning-soft px-1.5 py-px text-[9.5px] font-medium text-warning">
                Draft — requires review
              </span>
            </div>
            <p className="text-[12.5px] leading-snug font-medium">Replace Seagate ST12000NM0008 — Rack B-14 · Bay 23</p>
            <TicketRow label="Observed evidence">
              Pending sectors 0 → 24 <Cite n={2} />
              <br />
              Model score 0.82 <Cite n={1} />
            </TicketRow>
            <TicketRow label="Procedure">Hot-swap replacement, Storage Pod 6.0 §4.2</TicketRow>
            <TicketRow label="Missing information">
              <span className="text-danger">Assigned technician — not in records</span>
            </TicketRow>
            <div className="mt-auto flex gap-1.5 pt-1">
              <span className="flex-1 rounded-md bg-primary py-1 text-center text-[10.5px] font-medium text-primary-foreground">
                Draft preview
              </span>
              <span className="flex-1 rounded-md border border-border py-1 text-center text-[10.5px]">Concept only</span>
            </div>
          </div>
        </div>
      </div>
      <figcaption className="mt-4 text-center text-xs text-muted-foreground">
        Non-interactive concept illustration. Open workspace for the current local demo.
      </figcaption>
    </figure>
  )
}
