import { BookOpen, Database, MessageSquare } from 'lucide-react'

function Connector() {
  return <div aria-hidden="true" className="flex items-center justify-center py-1 lg:px-1 lg:py-0"><div className="h-8 w-px bg-[repeating-linear-gradient(to_bottom,var(--periwinkle)_0_4px,transparent_4px_8px)] lg:h-px lg:w-12 lg:bg-[repeating-linear-gradient(to_right,var(--periwinkle)_0_4px,transparent_4px_8px)]" /></div>
}

export function Workflow() {
  return (
    <section aria-labelledby="workflow-heading" className="bg-stone/60">
      <div className="mx-auto max-w-6xl px-5 py-20 sm:px-8 lg:py-24">
        <h2 id="workflow-heading" className="max-w-xl text-2xl font-semibold tracking-tight text-balance sm:text-3xl">Two evidence sources, one investigation.</h2>
        <div className="mt-12 flex flex-col items-stretch lg:flex-row lg:items-center">
          <ul aria-label="Separate evidence sources" className="flex min-w-0 flex-1 flex-col gap-4 lg:flex-row">
            <li className="flex flex-col gap-3 rounded-xl border border-border bg-card p-5 lg:w-60">
              <div className="flex items-center gap-2"><Database className="size-4 text-muted-foreground" aria-hidden="true" /><h3 className="text-sm font-medium">Stored structured evidence</h3></div>
              <p className="self-start rounded-md bg-mist/60 px-1.5 py-px text-xs font-medium">Exact historical snapshots</p>
              <p className="text-xs leading-relaxed text-muted-foreground">Immutable predictions and feature snapshots, SMART histories, and prepared SHAP explanations where available.</p>
            </li>
            <li className="flex min-w-0 flex-1 flex-col gap-3 rounded-xl border border-dashed border-periwinkle/50 bg-background/60 p-5">
              <div className="flex items-center gap-2"><BookOpen className="size-4 text-muted-foreground" aria-hidden="true" /><h3 className="text-sm font-medium">Reviewed reference retrieval</h3></div>
              <ul className="grid gap-2 sm:grid-cols-2">
                {['Manufacturer specifications', 'General SMART guidance', 'Feature definitions', 'Interpretation limits'].map(label => <li key={label} className="min-w-0 rounded-lg bg-card px-3 py-2 text-sm">{label}</li>)}
              </ul>
              <p className="text-xs leading-relaxed text-muted-foreground">A separate corpus and retrieval path, with attributed passages. Coverage does not guarantee a replacement procedure.</p>
            </li>
          </ul>
          <Connector />
          <div className="flex flex-col gap-3 rounded-xl border border-border bg-card p-5 lg:w-60">
            <div className="flex items-center gap-2"><MessageSquare className="size-4 text-muted-foreground" aria-hidden="true" /><h3 className="text-sm font-medium">Assistant explanation</h3></div>
            <p className="self-start rounded-md bg-lavender/70 px-1.5 py-px text-xs font-medium">Evidence-based investigation</p>
            <p className="text-xs leading-relaxed text-muted-foreground">Retrieve evidence on request, compare it, cite sources and state what remains unknown. A model explanation is not a physical diagnosis.</p>
          </div>
        </div>
        <p className="mt-6 max-w-3xl text-sm leading-relaxed text-muted-foreground">The agent chooses relevant evidence tools and reviewed-document retrieval before answering. The workspace keeps saved chats and inspectable sources; interpretation and live lifecycle limits are documented separately.</p>
      </div>
    </section>
  )
}
