import { ArrowRight } from 'lucide-react'
import Link from 'next/link'

const KINDS = [
  {
    tag: 'Historical evidence',
    cls: 'border-mist bg-mist/60',
    title: '266 curated drives',
    body: 'Toshiba MG07ACA14TA and MG08ACA16TA drives from the public Backblaze dataset. Visible telemetry spans 16 April–15 May 2026, with missing observations preserved. Warm-up data from 15 April is separate. This sample is not a representative fleet.',
  },
  {
    tag: 'Stored outputs',
    cls: 'border-lavender bg-lavender/70',
    title: 'Model interpretation',
    body: 'Scores are uncalibrated model outputs, not failure probabilities. Model flags are threshold crossings, distinct from emitted research alerts and actual failures. SHAP explains model contributions in raw log-odds, not physical causes or maintenance recommendations.',
  },
  {
    tag: 'Scripted browser',
    cls: 'border-border bg-card',
    title: 'Prepared responses',
    body: 'The browser streams explicitly labelled scripted text and can inspect real stored predictions. It does not perform live LLM reasoning or document retrieval. Reviewed-reference retrieval and real-LLM evaluation are separate parts of the project.',
  },
]

export function DemoEnvironment() {
  return (
    <section aria-labelledby="demo-heading" className="mx-auto max-w-6xl px-5 py-20 sm:px-8 lg:py-24">
      <div className="grid gap-12 lg:grid-cols-[0.8fr_1.2fr] lg:gap-16">
        <div className="flex flex-col gap-4">
          <h2 id="demo-heading" className="text-2xl font-semibold tracking-tight text-balance sm:text-3xl">
            A historical demo, clearly labelled.
          </h2>
          <p className="leading-relaxed text-pretty text-muted-foreground">
            Historical “today” is 15 May 2026. The evidence comes from that fixed investigation demo;
            scripted responses describe how the current browser operates. These are separate limits,
            and neither establishes what is happening to a drive today.
          </p>
        </div>
        <dl className="flex flex-col divide-y divide-border border-y border-border">
          {KINDS.map((k) => (
            <div key={k.title} className="grid gap-2 py-5 sm:grid-cols-[11rem_1fr] sm:gap-6">
              <dt className="flex flex-col items-start gap-2">
                <span className={`rounded-md border px-1.5 py-px text-[11px] font-medium ${k.cls}`}>{k.tag}</span>
                <span className="font-medium">{k.title}</span>
              </dt>
              <dd className="leading-relaxed text-pretty text-muted-foreground">{k.body}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  )
}

export function DocsCta() {
  return (
    <section className="mx-auto max-w-6xl px-5 pb-24 sm:px-8">
      <div className="flex flex-col gap-6 rounded-2xl bg-lavender/60 px-6 py-10 sm:px-10 md:flex-row md:items-center md:justify-between">
        <div className="flex max-w-xl flex-col gap-2">
          <h2 className="text-xl font-semibold tracking-tight">Read how it was built and how it&apos;s evaluated.</h2>
          <p className="leading-relaxed text-pretty text-muted-foreground">
            Stored model evidence, reference retrieval and separate evaluation checks — with their scope and interpretation limits.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Link
            href="/docs"
            className="inline-flex items-center gap-2 rounded-lg bg-foreground px-4 py-2.5 text-sm font-medium text-background transition-colors hover:bg-foreground/90"
          >
            Technical documentation
            <ArrowRight className="size-4" aria-hidden="true" />
          </Link>
          <Link
            href="/docs#evaluation"
            className="inline-flex items-center rounded-lg border border-foreground/15 bg-card px-4 py-2.5 text-sm font-medium transition-colors hover:border-foreground/30"
          >
            Evaluation methodology
          </Link>
        </div>
      </div>
    </section>
  )
}
