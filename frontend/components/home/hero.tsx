import { ArrowRight } from 'lucide-react'
import Link from 'next/link'
import { HeroPreview } from './hero-preview'

export function Hero() {
  return (
    <section className="mx-auto grid grid-cols-1 max-w-6xl items-center gap-14 px-5 pt-14 pb-20 sm:px-8 lg:grid-cols-[0.9fr_1.1fr] lg:gap-12 lg:pt-20 lg:pb-28">
      <div className="flex min-w-0 flex-col items-start gap-7">
        <p className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3 py-1 text-xs text-muted-foreground">
          <span className="size-1.5 rounded-full bg-primary" aria-hidden="true" />
          Academic GenAI project · Historical demo
        </p>
        <h1 className="text-4xl leading-[1.08] font-semibold tracking-tight text-balance sm:text-5xl lg:text-[3.4rem]">
          Understand drive warnings through evidence.
        </h1>
        <p className="max-w-md text-lg leading-relaxed text-pretty text-muted-foreground">
          Explore stored predictions, SMART history and model explanations for one drive or compare several.
          The default demo uses scripted responses; live agent mode requires explicit configuration.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <Link
            href="/workspace"
            className="inline-flex items-center gap-2 rounded-lg bg-primary px-5 py-2.5 text-[15px] font-medium text-primary-foreground transition-colors hover:bg-primary/90"
          >
            Open workspace
            <ArrowRight className="size-4" aria-hidden="true" />
          </Link>
          <Link
            href="#how-it-works"
            className="inline-flex items-center rounded-lg px-4 py-2.5 text-[15px] font-medium text-foreground transition-colors hover:bg-stone"
          >
            Explore how it works
          </Link>
        </div>
      </div>
      <HeroPreview />
    </section>
  )
}
