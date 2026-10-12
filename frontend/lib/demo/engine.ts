import { formatDate, getCase, locationLine, SMART_LABELS, STATUS_META, windowDates } from './cases'
import { getSource, PROCEDURES } from './sources'
import type {
  ActivityStep,
  AssistantMessage,
  Block,
  Conversation,
  DemoCase,
  SmartKey,
  StorageSystem,
  TicketDraft,
} from './types'

export const SUGGESTED_PROMPTS = [
  'Explain this drive’s warning.',
  'Find the relevant maintenance procedure.',
  'What information is missing?',
  'Prepare a maintenance ticket.',
]

export const STORAGE_OPTIONS = ['Storage Pod 6.0', 'Storage Pod 5.0', 'I’m not sure'] as const

type Intent = 'explain' | 'procedure' | 'missing' | 'ticket' | 'answer' | 'unknown'

export interface EngineResult {
  activity: ActivityStep[]
  blocks: Block[]
  sources: string[]
  storageAnswer?: Conversation['storageAnswer']
  buildTicket?: boolean
}

let counter = 0
export function uid(prefix = 'id') {
  counter += 1
  return `${prefix}-${Date.now().toString(36)}-${counter}`
}

function hasPendingQuestion(convo: Conversation) {
  const last = [...convo.messages].reverse().find((m) => m.role === 'assistant')
  return (
    last?.role === 'assistant' &&
    last.blocks.some((b) => b.type === 'question' && !b.answered)
  )
}

export function detectIntent(text: string, convo: Conversation): Intent {
  const t = text.toLowerCase()
  if (hasPendingQuestion(convo) && /(6\.0|pod 6|5\.0|pod 5|not sure|don.t know|unknown)/.test(t)) {
    return 'answer'
  }
  if (/ticket|draft|write.?up/.test(t)) return 'ticket'
  if (/missing|information|prerequisite|need|inventory|spare|warranty/.test(t)) return 'missing'
  if (/procedure|replace|steps|how do i|manual|document/.test(t)) return 'procedure'
  if (/explain|why|warning|alert|score|shap|measure/.test(t)) return 'explain'
  return 'unknown'
}

function resolvedSystem(c: DemoCase, convo: Conversation): StorageSystem | null {
  if (c.asset.storageSystem) return c.asset.storageSystem
  if (convo.storageAnswer && convo.storageAnswer !== 'unknown') return convo.storageAnswer
  return null
}

function featureToKey(feature: string): SmartKey | null {
  const m = feature.match(/^smart_(\d+)_raw$/)
  if (!m) return null
  const key = `smart_${m[1]}` as SmartKey
  return key in SMART_LABELS ? key : null
}

function explain(c: DemoCase): EngineResult {
  const dates = windowDates(c.analysisDate)
  const above = c.score >= c.threshold
  const keys = c.contributors
    .map((x) => featureToKey(x.feature))
    .filter((k): k is SmartKey => !!k)
    .slice(0, 3)
  const top = c.contributors.filter((x) => x.value > 0).slice(0, 2)

  const blocks: Block[] = [
    {
      type: 'text',
      text: `**${c.serial}** (${c.vendor} ${c.model}, ${c.capacity}) has a model score of **${c.score.toFixed(2)}** on ${formatDate(c.analysisDate)}, ${above ? 'above' : 'below'} the demo alert threshold of ${c.threshold.toFixed(2)} [[score]].`,
    },
    { type: 'text', text: `${c.explainSummary} [[tel]]` },
    {
      type: 'metrics',
      title: `Measurements · ${formatDate(dates[0])} → ${formatDate(dates[dates.length - 1])}`,
      sourceId: 'tel',
      rows: keys.map((k) => {
        const series = c.telemetry[k]
        const from = series[0]
        const to = series[series.length - 1]
        const unit = SMART_LABELS[k].unit === '°C' ? ' °C' : ''
        return {
          label: `${SMART_LABELS[k].name} (${SMART_LABELS[k].short.replace('SMART ', '')})`,
          from: `${from}${unit}`,
          to: `${to}${unit}`,
          trend: to > from ? 'up' : to < from ? 'down' : 'flat',
        }
      }),
    },
    {
      type: 'text',
      text: `The largest contributors to the score are ${top.map((x) => x.label.toLowerCase()).join(' and ')}. These show what the model relied on — not a confirmed physical cause [[doc:shap]].`,
    },
  ]
  if (c.explainNote) blocks.push({ type: 'text', text: `${c.explainNote} [[doc:smart]]` })
  blocks.push({
    type: 'suggestions',
    items: ['Find the relevant maintenance procedure.', 'What information is missing?'],
  })

  return {
    activity: [
      { label: 'Fetching drive telemetry', tool: 'get_drive_telemetry', detail: `30 daily rows · ${c.serial}` },
      { label: 'Reading model score', tool: 'get_model_score', detail: '1 prepared score' },
      { label: 'Explaining the prediction', tool: 'explain_prediction', detail: `${c.contributors.length} SHAP contributors` },
    ],
    blocks,
    sources: [],
  }
}

function procedureBlocks(c: DemoCase, system: StorageSystem, provided: boolean): Block[] {
  const proc = PROCEDURES[system]
  const blocks: Block[] = []
  if (provided) {
    blocks.push({
      type: 'text',
      text: `Thanks. I’ll record **${system}** as technician-provided in the ticket, since it isn’t in the asset record [[asset]].`,
    })
  } else {
    blocks.push({
      type: 'text',
      text: `The asset record lists this drive in a **${system}** chassis [[asset]], so the applicable procedure is the ${proc.title.toLowerCase()} [[${proc.docId}]].`,
    })
  }
  if (c.id === 'crc') {
    blocks.push({
      type: 'text',
      text: 'Because only CRC errors are rising, the triage guide recommends reseating the drive and inspecting the connector before replacing media [[doc:crc]].',
    })
  }
  blocks.push({ type: 'procedure', title: proc.title, system, steps: proc.steps, sourceId: proc.docId })
  const prereq: string[] = ['Redundancy group healthy before removal']
  if (c.spare && c.spare.qty > 0) prereq.push(`Approved spare reserved — ${c.spare.qty} in ${c.spare.location}`)
  else prereq.push('Approved spare — none available in inventory')
  if (system === 'Storage Pod 5.0') prereq.push('Maintenance window booked (pod must be powered down)')
  blocks.push({ type: 'text', text: 'Prerequisites from the checklist [[doc:prereq]]:' })
  blocks.push({ type: 'list', items: prereq })
  return blocks
}

function procedure(c: DemoCase, convo: Conversation): EngineResult {
  const activity: ActivityStep[] = [
    { label: 'Fetching asset record', tool: 'get_asset_record', detail: `1 record · ${c.asset.assetId}` },
    { label: 'Finding the applicable procedure', tool: 'search_maintenance_docs', detail: '4 passages retrieved' },
  ]
  const system = resolvedSystem(c, convo)
  if (system) {
    return { activity, blocks: procedureBlocks(c, system, !c.asset.storageSystem), sources: [] }
  }
  if (convo.storageAnswer === 'unknown') {
    return {
      activity,
      blocks: [
        {
          type: 'text',
          text: 'The storage system is still unknown, so I haven’t selected a procedure. The two candidates differ in whether the pod must be powered down [[doc:pod6]] [[doc:pod5]].',
        },
        {
          type: 'list',
          items: [
            'Check the chassis label at the drive’s rack, or',
            'Ask the asset owner to fill in the enclosure field.',
          ],
        },
      ],
      sources: [],
    }
  }
  return {
    activity,
    blocks: [
      {
        type: 'text',
        text: `The asset record for ${c.asset.assetId} doesn’t include an enclosure model [[asset]]. Replacement steps differ between chassis types — Pod 6.0 supports hot-swap, Pod 5.0 must be powered down [[doc:pod6]] [[doc:pod5]].`,
      },
      {
        type: 'question',
        prompt: 'Which storage system is this drive installed in?',
        options: [...STORAGE_OPTIONS],
      },
    ],
    sources: [],
  }
}

function answer(c: DemoCase, text: string): EngineResult {
  const t = text.toLowerCase()
  const activity: ActivityStep[] = [
    { label: 'Finding the applicable procedure', tool: 'search_maintenance_docs', detail: '3 passages retrieved' },
  ]
  if (/6\.0|pod 6/.test(t) || /5\.0|pod 5/.test(t)) {
    const system: StorageSystem = /6\.0|pod 6/.test(t) ? 'Storage Pod 6.0' : 'Storage Pod 5.0'
    return { activity, blocks: procedureBlocks(c, system, true), sources: [], storageAnswer: system }
  }
  return {
    activity: [],
    blocks: [
      {
        type: 'text',
        text: 'Understood. I won’t pick a procedure without it — choosing the wrong one could mean pulling a drive from a powered pod. I’ll list the storage system under **Missing information** in the ticket.',
      },
      {
        type: 'suggestions',
        items: ['What information is missing?', 'Prepare a maintenance ticket.'],
      },
    ],
    sources: [],
    storageAnswer: 'unknown',
  }
}

export function checklist(c: DemoCase, convo: Conversation) {
  const system = resolvedSystem(c, convo)
  const items: Extract<Block, { type: 'checklist' }>['items'] = []
  items.push({ label: 'Drive identity and telemetry', status: 'ok', detail: `${c.serial} · 30-day window` })
  const loc = [c.asset.rack, c.asset.pod, c.asset.bay]
  items.push(
    loc.every(Boolean)
      ? { label: 'Physical location', status: 'ok', detail: locationLine(c) }
      : { label: 'Physical location', status: 'missing', detail: `${locationLine(c)} — pod and bay not recorded` },
  )
  items.push(
    c.asset.storageSystem
      ? { label: 'Storage system', status: 'ok', detail: c.asset.storageSystem }
      : system
        ? { label: 'Storage system', status: 'warn', detail: `${system} (technician-provided)` }
        : { label: 'Storage system', status: 'missing', detail: 'Enclosure field empty' },
  )
  items.push(
    !c.spare
      ? { label: 'Approved spare', status: 'missing', detail: 'No inventory entry for this model' }
      : c.spare.qty === 0
        ? { label: 'Approved spare', status: 'missing', detail: `0 in stock · ${c.spare.location}` }
        : { label: 'Approved spare', status: 'ok', detail: `${c.spare.qty} in ${c.spare.location}` },
  )
  items.push(
    !c.warranty
      ? { label: 'Warranty', status: 'missing', detail: 'No record found for this serial' }
      : c.warranty.status === 'active'
        ? { label: 'Warranty', status: 'ok', detail: `Active until ${formatDate(c.warranty.until)}` }
        : c.warranty.status === 'expiring'
          ? { label: 'Warranty', status: 'warn', detail: `Expires ${formatDate(c.warranty.until)}` }
          : { label: 'Warranty', status: 'warn', detail: `Expired ${formatDate(c.warranty.until)} — disposal process` },
  )
  items.push(
    system === 'Storage Pod 5.0'
      ? { label: 'Maintenance window', status: 'missing', detail: 'Required for Pod 5.0 — not booked' }
      : system === 'Storage Pod 6.0'
        ? { label: 'Maintenance window', status: 'ok', detail: 'Not required for hot-swap' }
        : { label: 'Maintenance window', status: 'missing', detail: 'Depends on storage system' },
  )
  items.push({ label: 'Assigned technician', status: 'missing', detail: 'Not held in these records' })
  return items
}

function missing(c: DemoCase, convo: Conversation): EngineResult {
  const items = checklist(c, convo)
  const open = items.filter((i) => i.status !== 'ok').length
  return {
    activity: [
      { label: 'Fetching asset record', tool: 'get_asset_record', detail: `1 record · ${c.asset.assetId}` },
      { label: 'Checking spare inventory', tool: 'check_spare_inventory', detail: c.spare ? '1 record' : '0 records' },
      { label: 'Looking up warranty', tool: 'get_warranty_record', detail: c.warranty ? '1 record' : '0 records' },
    ],
    blocks: [
      {
        type: 'text',
        text: `Here’s what the records cover. ${open} item${open === 1 ? ' is' : 's are'} still open [[asset]] [[inv]] [[war]].`,
      },
      { type: 'checklist', title: 'Ticket readiness', items },
      {
        type: 'text',
        text: 'I’ve left missing items blank rather than filling them in from assumptions.',
      },
      { type: 'suggestions', items: ['Prepare a maintenance ticket.'] },
    ],
    sources: [],
  }
}

function ticket(c: DemoCase): EngineResult {
  const blocks: Block[] = [
    {
      type: 'text',
      text: 'I’ve prepared a draft in the Ticket panel. Anything I couldn’t confirm from the records is listed under **Missing information** instead of being filled in.',
    },
    { type: 'ticket-ready', title: ticketTitle(c) },
  ]
  if (c.status === 'watch' || c.status === 'cleared') {
    blocks.push({
      type: 'text',
      text: `This drive is currently ${c.status === 'watch' ? 'below the alert threshold' : 'back below the threshold'}, so I framed it as a review rather than a replacement [[score]].`,
    })
  }
  blocks.push({ type: 'text', text: 'It’s a draft — please review and edit before submitting it anywhere.' })
  return {
    activity: [
      { label: 'Collecting evidence', tool: 'collect_case_context', detail: '5 records · 3 documents' },
      { label: 'Composing ticket draft', tool: 'compose_ticket_draft', detail: '7 fields' },
    ],
    blocks,
    sources: [],
    buildTicket: true,
  }
}

function unknown(): EngineResult {
  return {
    activity: [],
    blocks: [
      {
        type: 'text',
        text: 'This prototype answers a prepared set of questions about the selected case, so I can’t respond to that freely. Try one of these:',
      },
      { type: 'suggestions', items: SUGGESTED_PROMPTS },
    ],
    sources: [],
  }
}

function collectSources(blocks: Block[]) {
  const ids: string[] = []
  const add = (id: string) => !ids.includes(id) && ids.push(id)
  for (const b of blocks) {
    if (b.type === 'text' || b.type === 'question') {
      const text = b.type === 'text' ? b.text : b.prompt
      for (const m of text.matchAll(/\[\[([^\]]+)\]\]/g)) add(m[1])
    }
    if (b.type === 'metrics' || b.type === 'procedure') add(b.sourceId)
  }
  return ids
}

export function respond(text: string, convo: Conversation): EngineResult {
  const c = getCase(convo.caseId)
  const intent = detectIntent(text, convo)
  const result =
    intent === 'explain'
      ? explain(c)
      : intent === 'procedure'
        ? procedure(c, convo)
        : intent === 'answer'
          ? answer(c, text)
          : intent === 'missing'
            ? missing(c, convo)
            : intent === 'ticket'
              ? ticket(c)
              : unknown()
  result.sources = collectSources(result.blocks)
  return result
}

export function markQuestionAnswered(convo: Conversation, text: string): Conversation['messages'] {
  return convo.messages.map((m) =>
    m.role === 'assistant'
      ? {
          ...m,
          blocks: m.blocks.map((b) => (b.type === 'question' && !b.answered ? { ...b, answered: text } : b)),
        }
      : m,
  )
}

function ticketTitle(c: DemoCase) {
  const target = `${c.vendor} ${c.model} (${c.serial})`
  if (c.status === 'watch') return `Investigate ${target} — ${locationLine(c)}`
  if (c.status === 'cleared') return `Review cleared warning on ${target}`
  return `Replace ${target} — ${locationLine(c)}`
}

export function buildTicket(c: DemoCase, convo: Conversation): TicketDraft {
  const system = resolvedSystem(c, convo)
  const proc = system ? PROCEDURES[system] : null
  const systemLine = c.asset.storageSystem
    ? `${c.asset.storageSystem} (asset record)`
    : system
      ? `${system} (technician-provided — not in asset record)`
      : 'Not recorded'
  const top = c.contributors.filter((x) => x.value > 0).slice(0, 3)
  const items = checklist(c, convo)
  const sources = ['tel', 'score', 'asset', 'inv', 'war', ...(proc ? [proc.docId] : []), 'doc:prereq']

  return {
    title: ticketTitle(c),
    priority:
      c.status === 'alert' || c.status === 'persistent'
        ? 'Planned replacement — confirm urgency with team lead'
        : 'Review — no active alert',
    asset: [
      `Asset ID: ${c.asset.assetId}`,
      `Serial: ${c.serial}`,
      `Model: ${c.vendor} ${c.model} · ${c.capacity}`,
      `Location: ${c.asset.datacenter} · ${locationLine(c)}`,
      `Storage system: ${systemLine}`,
      `Warranty: ${c.warranty ? `${c.warranty.status}, until ${c.warranty.until}` : 'No record found'}`,
    ].join('\n'),
    evidence: [
      `Model score ${c.score.toFixed(2)} on ${c.analysisDate} (alert threshold ${c.threshold.toFixed(2)}; uncalibrated score). Status: ${STATUS_META[c.status].label}.`,
      c.explainSummary,
      `Top model contributors (not confirmed causes): ${top.map((x) => `${x.label} = ${x.observed}`).join('; ')}.`,
    ].join('\n'),
    procedure: proc
      ? `${proc.title} — ${system}\n${proc.steps.map((s, i) => `${i + 1}. ${s}`).join('\n')}`
      : 'Not selected — storage system is unknown. See Missing information.',
    prerequisites: [
      '- Redundancy group healthy before removal',
      c.spare && c.spare.qty > 0
        ? `- Approved spare reserved (${c.spare.qty} available, ${c.spare.location})`
        : '- Approved spare: none available — procurement needed',
      c.warranty && c.warranty.status !== 'expired'
        ? '- Retain removed drive for warranty claim'
        : '- Follow secure-disposal process for removed drive',
      ...(system === 'Storage Pod 5.0' ? ['- Maintenance window booked (power-down required)'] : []),
    ].join('\n'),
    missing:
      items
        .filter((i) => i.status !== 'ok')
        .map((i) => `- ${i.label}: ${i.detail}`)
        .join('\n') || '- None identified',
    sources,
    updatedAt: new Date().toISOString(),
  }
}

export function ticketToMarkdown(t: TicketDraft, c: DemoCase) {
  return [
    `# ${t.title}`,
    '',
    '> DRAFT — requires review. Prepared by DrivePulse from historical demo data and simulated records.',
    '',
    `**Priority:** ${t.priority}`,
    '',
    '## Asset details',
    t.asset,
    '',
    '## Observed evidence',
    t.evidence,
    '',
    '## Relevant procedure',
    t.procedure,
    '',
    '## Prerequisites',
    t.prerequisites,
    '',
    '## Missing information',
    t.missing,
    '',
    '## Sources',
    ...t.sources.map((id) => {
      const s = getSource(id, c)
      return `- ${s.title} — ${s.meta}`
    }),
  ].join('\n')
}

function runScript(id: string, caseId: string, title: string, updatedLabel: string, prompts: string[]) {
  let convo: Conversation = {
    id,
    caseId,
    title,
    updatedLabel,
    messages: [],
    storageAnswer: null,
    ticket: null,
  }
  const c = getCase(caseId)
  for (const p of prompts) {
    const r = respond(p, convo)
    const messages = r.storageAnswer ? markQuestionAnswered(convo, p) : convo.messages
    const assistant: AssistantMessage = {
      id: `${id}-a${messages.length}`,
      role: 'assistant',
      status: 'done',
      activity: r.activity,
      activityDone: r.activity.length,
      blocks: r.blocks,
      sources: r.sources,
    }
    convo = {
      ...convo,
      storageAnswer: r.storageAnswer ?? convo.storageAnswer,
      messages: [...messages, { id: `${id}-u${messages.length}`, role: 'user', text: p }, assistant],
    }
    if (r.buildTicket) convo = { ...convo, ticket: buildTicket(c, convo) }
  }
  return convo
}

export function initialConversations(): Conversation[] {
  return [
    runScript('sample-1', 'rising-pending', 'Pending sectors on ZJV2K7Q1', 'Today', [
      'Explain this drive’s warning.',
      'Find the relevant maintenance procedure.',
      'Storage Pod 6.0',
      'What information is missing?',
      'Prepare a maintenance ticket.',
    ]),
    runScript('sample-2', 'incomplete', 'Missing records for X0F1A2B3C', 'Yesterday', [
      'Find the relevant maintenance procedure.',
    ]),
    runScript('sample-3', 'persistent', 'Why is 8HKX3P2H still flagged?', '2 days ago', [
      'Explain this drive’s warning.',
    ]),
  ]
}
