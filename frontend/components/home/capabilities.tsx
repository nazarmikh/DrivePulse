const ITEMS = [
  {
    n: '01',
    title: 'Understand the alert',
    body: 'See the model score, the SMART measurements behind it, and which features the model relied on — explained in plain language.',
  },
  {
    n: '02',
    title: 'Find the relevant procedure',
    body: 'Retrieve the maintenance steps for the storage system the drive is actually installed in. If that detail is missing, the assistant asks.',
  },
  {
    n: '03',
    title: 'Prepare the ticket',
    body: 'Collect evidence, prerequisites, spare inventory, and warranty status into an editable draft. Gaps are listed, never filled in.',
  },
]

export function Capabilities() {
  return (
    <section id="how-it-works" className="scroll-mt-20 border-t border-border">
      <div className="mx-auto max-w-6xl px-5 py-20 sm:px-8 lg:py-24">
        <div className="flex max-w-2xl flex-col gap-4">
          <p className="text-sm font-medium text-primary">How it works</p>
          <h2 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
            The model raises the warning. The assistant prepares the work.
          </h2>
          <p className="leading-relaxed text-pretty text-muted-foreground">
            A prediction model scores historical drive telemetry. DrivePulse doesn&apos;t make that prediction — it
            retrieves the records around it, explains them, asks when something is missing, and drafts the ticket for
            you to review.
          </p>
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
