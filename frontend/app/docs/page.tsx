import type { Metadata } from 'next'
import Link from 'next/link'
import { SiteHeader } from '@/components/site/site-header'
import { SiteFooter } from '@/components/site/site-footer'
import { GITHUB_URL } from '@/lib/site'

export const metadata: Metadata = {
  title: 'Documentation',
  description: 'Using the local DrivePulse demo and understanding its evidence and limits.',
}
const repository = `${GITHUB_URL}/blob/main`
const section = 'scroll-mt-24 space-y-3 border-t border-border pt-8'
const link = 'text-primary underline underline-offset-4 hover:text-foreground'

export default function DocsPage() {
  return <><SiteHeader /><main id="documentation" className="mx-auto max-w-3xl space-y-10 px-5 py-12 leading-relaxed sm:px-8 sm:py-16">
    <div className="space-y-4"><p className="text-sm font-medium text-primary">Local demo guide</p>
      <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Using DrivePulse</h1>
      <p className="text-muted-foreground">Investigate stored drive evidence in a historical demo dated <time dateTime="2026-05-15">15 May 2026</time>. The curated sample contains 266 Toshiba MG07ACA14TA and MG08ACA16TA drives. Visible telemetry spans 16 April–15 May 2026; missing observations remain missing and 15 April warm-up data is separate.</p>
      <Link href="/workspace" className="inline-flex rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90">Open workspace</Link>
    </div>
    <nav aria-label="Documentation sections" className="flex flex-wrap gap-x-5 gap-y-2 text-sm"><a href="#chat" className={link}>Chat and sources</a><a href="#uploads" className={link}>Your HDD reports</a><a href="#evidence" className={link}>Reading evidence</a><a href="#privacy" className={link}>Local access</a><a href="#evaluation" className={link}>Evaluation</a></nav>
    <section id="chat" aria-labelledby="chat-heading" className={section}>
      <h2 id="chat-heading" className="text-xl font-semibold tracking-tight">Chat and sources</h2>
      <p>Choose New chat to begin, then choose Research dataset or Your HDD reports. The mode selector disappears after the first message; New chat brings it back. Saved chats reopen in their original mode from the shared sidebar. Ask a general question without selecting a drive, or attach model-flagged cards. Choose drives also offers unflagged comparisons; change the saved-flag filter immediately, or type a serial or model to search automatically after a brief pause. Clearing the text reloads the current filter.</p>
      <p>Selecting a drive only attaches context. It does not send a message. Remove a drive using its chip, or reopen Choose drives. Each submitted question keeps its original drive and prediction-date references, even if later selections change.</p>
      <p>Open a source reference beneath an answer to inspect its supporting evidence: predictions, feature contributions, SMART history, drive notes, model metadata or reviewed passages. Drive-specific sources retain exact prediction and snapshot references. A source being present does not mean every claim in the answer is supported.</p>
      <p>The composer becomes Stop while a response is running. Stop preserves the question and any partial answer; stopped, failed and incomplete answers are labelled. Retry creates another attempt for the same question. You can keep editing a draft during generation.</p>
      <p>Saved chats appear in the sidebar. Reopen them to restore messages and submitted context. Switching chats or disconnecting the stream does not stop generation; reconnecting or reloading retrieves saved output without submitting again. Unsent drafts and unsubmitted selection changes are not saved across reloads. Delete in a chat’s three-dot menu removes that chat.</p>
    </section>
    <section id="uploads" aria-labelledby="uploads-heading" className={section}>
      <h2 id="uploads-heading" className="text-xl font-semibold tracking-tight">Your own HDD reports</h2>
      <p>The <Link className={link} href="/workspace?mode=uploads">Your HDD reports mode</Link> keeps uploaded evidence separate from the historical research dataset. It accepts smartctl JSON exports for ATA/SATA hard disks, up to 2 MiB per file. Use smartctl’s extended JSON export (<code>-x -j</code>) for the correct device; DrivePulse does not run commands on your drive. SSD, NVMe, text, CSV, PDF and screenshot imports are not supported in this version.</p>
      <p>Upload a report, inspect its detected model, observation time, available attributes and missing information, then confirm import. Supply a missing exact model or optional observation time explicitly. Redacted serials are not drive identities; use a local label and explicitly associate later reports when needed. Original bytes and reported raw/normalized values are retained.</p>
      <p>Use the plus button in the uploaded-mode message input to attach a JSON report, then preview and confirm it. Saved chats from both modes appear together in the sidebar; opening one selects its matching mode. Select reports to investigate them through chat. One report is one observation; multiple dated reports can support comparisons. This mode has no LightGBM predictions, SHAP or research flags. A reported SMART pass does not guarantee health, and a raw difference does not establish a physical fault or known unit.</p>
      <p>Live documentation tools check applicable reviewed references and automatically look up official sources when needed. Model identity and the search query leave the local machine during web lookup. Sources are cited and cached; unavailable vendor encodings remain unresolved. Scripted mode makes no live interpretation or web requests.</p>
      <p>Deleting a report removes its stored original and makes its report sources unavailable. Previously saved answer text remains until the relevant chat is deleted. This remains a local prototype without individual accounts or ownership controls.</p>
    </section>
    <section id="evidence" aria-labelledby="evidence-heading" className={section}>
      <h2 id="evidence-heading" className="text-xl font-semibold tracking-tight">Reading evidence carefully</h2>
      <p>The workspace explicitly identifies its provider. Scripted mode returns labelled test responses; live Anthropic mode uses paid API calls to investigate stored evidence and retrieve reviewed documentation. Live-provider acceptance testing is recorded separately from scripted tests. Selecting drives or opening a chat does not create new predictions or SHAP calculations.</p>
      <p>This is a curated historical sample, not a representative fleet. A model flag means a saved threshold crossing. It is distinct from an emitted research alert or a recorded failure. Scores are uncalibrated model outputs, not calibrated failure probabilities or maintenance recommendations.</p>
      <p>Stored SHAP contributions explain a particular model and feature snapshot in raw log-odds. They are not probability percentage points, SMART units, physical failure causes or instructions to replace a drive. A top-contributor view may show only part of the explanation.</p>
      <p>SMART raw and normalized values have different meanings. Raw encodings and units may depend on the manufacturer and attribute; an undecoded raw value is not automatically a count or temperature. Missing measurements and missing dates remain missing, rather than zero.</p>
      <p>The homepage shows a non-interactive comparison illustration with no individual drive measurements. Reviewed references cover manufacturer specifications, general SMART guidance, feature definitions and interpretation limits; they do not guarantee a hardware replacement procedure. The workspace has no ticket workflow, inventory, warranty or installed-system lookup, or automated maintenance actions.</p>
      <p className="text-sm">More detail: <a className={link} href={`${repository}/docs/demo-dataset.md`}>demo evidence</a>, <a className={link} href={`${repository}/docs/stored-explanations.md`}>stored explanations</a> and <a className={link} href={`${repository}/knowledge/README.md`}>reference coverage and encoding caveats</a>.</p>
    </section>
    <section id="privacy" aria-labelledby="privacy-heading" className={section}>
      <h2 id="privacy-heading" className="text-xl font-semibold tracking-tight">Local access and saved chats</h2>
      <p>This is a local-only demo without authentication, individual accounts or per-user privacy boundaries. People with access to the local service can access saved chats and delete them. Keep sensitive information out of conversations; this is not a public or shared-user service.</p>
    </section>
    <section id="evaluation" aria-labelledby="evaluation-heading" className={section}>
      <h2 id="evaluation-heading" className="text-xl font-semibold tracking-tight">What evaluation establishes</h2>
      <p>Retrieval checks test whether reviewed passages can be found and attributed within the covered documents. They do not establish complete document coverage or prove an answer’s interpretation.</p>
      <p>Scripted integration tests exercise chat persistence, selection, streaming, source inspection and lifecycle controls with deterministic responses. They do not measure real-LLM answer quality.</p>
      <p>Real-LLM evaluation separately examines tool use, grounding, citations and abstention on defined questions. Results apply to the evaluated configuration and cases; none of these checks establishes universal answer correctness.</p>
      <p>Real-provider chat-service evaluation was completed in #42. Later bounded HTTP reviews found and repaired source-link defects and refined response guidance, while also recording remaining verbosity and unsupported attribution. The local live check confirmed Stop, retry and reload. Recovery during an active provider request and provider billing reconciliation were outside that check.</p>
      <p>Read the <a className={link} href={`${GITHUB_URL}/blob/e63c6c6664a88efd36b6ec6037eee9e744af28d1/docs/answer-presentation-review.md`}>dated live-review record (23 November 2026)</a>. This pinned record describes its tested configuration, not a universal guarantee for later prompts.</p>
      <p>See the maintained <a className={link} href={`${repository}/evaluation/README.md`}>assistant evaluation methodology</a> and <a className={link} href={`${repository}/knowledge/README.md#verification`}>retrieval verification documentation</a> for scope and limitations. The <a className={link} href={`${repository}/docs/live-acceptance.md`}>live lifecycle record</a> describes the separate manual checks.</p>
    </section>
  </main><SiteFooter /></>
}
