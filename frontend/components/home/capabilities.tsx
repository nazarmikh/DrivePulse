const ITEMS = [
  {
    n: '01',
    title: 'Select drives (optional)',
    body: 'Ask a general question, or attach one or more demo drives. Change selection without rewriting the context saved with earlier messages.',
  },
  {
    n: '02',
    title: 'Ask or compare',
    body: 'Use the keyless scripted preview or explicitly configure the live agent. Saved chats, Stop, retry and reconnect keep your investigation accessible.',
  },
  {
    n: '03',
    title: 'Inspect evidence',
    body: 'Open source references to inspect the exact stored prediction and snapshot. Keep missing evidence and interpretation limits in view.',
  },
]

export function Capabilities() {
  return (
    <section id="how-it-works" className="scroll-mt-20 border-t border-border">
      <div className="mx-auto max-w-6xl px-5 py-20 sm:px-8 lg:py-24">
        <div className="flex max-w-2xl flex-col gap-4">
          <p className="text-sm font-medium text-primary">How it works</p>
          <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">Investigate the warning. Keep the evidence in view.</h2>
          <p className="leading-relaxed text-pretty text-muted-foreground">Evidence belongs to a prediction date, feature snapshot and model version. Opening the workspace or selecting drives does not run scoring or SHAP calculations.</p>
        </div>
        <ol className="mt-14 grid gap-10 md:grid-cols-3 md:gap-0">
          {ITEMS.map((it) => (
            <li key={it.n} className="flex flex-col gap-3 md:border-l md:border-border md:px-8 md:first:border-0 md:first:pl-0">
              <span className="font-mono text-sm text-primary">{it.n}</span>
              <h3 className="text-lg font-semibold">{it.title}</h3>
              <p className="leading-relaxed text-pretty text-muted-foreground">{it.body}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}
