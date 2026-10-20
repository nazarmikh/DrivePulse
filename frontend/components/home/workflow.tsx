import { BookOpen, ClipboardCheck, Database, HardDrive, Package, ShieldCheck } from 'lucide-react'

function Connector() {
  return (
    <div aria-hidden="true" className="flex items-center justify-center py-1 lg:px-1 lg:py-0">
      <div className="h-8 w-px bg-[repeating-linear-gradient(to_bottom,var(--periwinkle)_0_4px,transparent_4px_8px)] lg:h-px lg:w-12 lg:bg-[repeating-linear-gradient(to_right,var(--periwinkle)_0_4px,transparent_4px_8px)]" />
    </div>
  )
}

export function Workflow() {
  return (
    <section aria-labelledby="workflow-heading" className="bg-stone/60">
      <div className="mx-auto max-w-6xl px-5 py-20 sm:px-8 lg:py-24">
        <h2 id="workflow-heading" className="max-w-xl text-2xl font-semibold tracking-tight text-balance sm:text-3xl">
          One alert, the records around it, and a ticket you review.
        </h2>

        <ol className="mt-12 flex flex-col items-stretch lg:flex-row lg:items-center">
          <li className="flex flex-col gap-3 rounded-xl border border-border bg-card p-5 lg:w-60">
            <div className="flex items-center gap-2">
              <HardDrive className="size-4 text-muted-foreground" aria-hidden="true" />
              <p className="text-sm font-medium">Drive alert</p>
            </div>
            <div className="flex items-baseline justify-between">
              <span className="font-mono text-2xl">0.82</span>
              <span className="rounded-md bg-danger-soft px-1.5 py-px text-xs font-medium text-danger">Alert raised</span>
            </div>
            <p className="text-xs leading-relaxed text-muted-foreground">Model score from historical SMART telemetry</p>
          </li>

          <Connector />

          <li className="flex flex-1 flex-col gap-3 rounded-xl border border-dashed border-periwinkle/50 bg-background/60 p-5">
            <p className="text-sm font-medium">Records and documentation, retrieved on request</p>
            <ul className="grid gap-2 sm:grid-cols-2">
              {[
                { icon: Database, label: 'Asset record', tag: 'Simulated' },
                { icon: Package, label: 'Spare inventory', tag: 'Simulated' },
                { icon: ShieldCheck, label: 'Warranty record', tag: 'Simulated' },
                { icon: BookOpen, label: 'Maintenance procedure', tag: 'Reference' },
              ].map(({ icon: Icon, label, tag }) => (
                <li key={label} className="flex items-center gap-2.5 rounded-lg bg-card px-3 py-2 text-sm">
                  <Icon className="size-4 text-primary" aria-hidden="true" />
                  {label}
                  <span className="ml-auto text-[11px] text-muted-foreground">{tag}</span>
                </li>
              ))}
            </ul>
          </li>

          <Connector />

          <li className="flex flex-col gap-3 rounded-xl border border-border bg-card p-5 lg:w-60">
            <div className="flex items-center gap-2">
              <ClipboardCheck className="size-4 text-muted-foreground" aria-hidden="true" />
              <p className="text-sm font-medium">Reviewed ticket</p>
            </div>
            <span className="self-start rounded-md bg-warning-soft px-1.5 py-px text-xs font-medium text-warning">
              Draft — requires review
            </span>
            <p className="text-xs leading-relaxed text-muted-foreground">
              Evidence, procedure, prerequisites, and missing information — with sources
            </p>
          </li>
        </ol>
      </div>
    </section>
  )
}
