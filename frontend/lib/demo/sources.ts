import { formatDate, locationLine, windowDates } from './cases'
import type { DemoCase, Source, StorageSystem } from './types'

export const PROCEDURES: Record<
  StorageSystem,
  { docId: string; title: string; steps: string[] }
> = {
  'Storage Pod 6.0': {
    docId: 'doc:pod6',
    title: 'Hot-swap drive replacement',
    steps: [
      'Confirm the drive serial on the bay label matches the asset record.',
      'Check that the drive’s redundancy group is healthy and no other member is degraded.',
      'Mark the drive as failing in the storage console so it stops accepting writes.',
      'Release the bay latch, wait 30 seconds for spin-down, then remove the drive.',
      'Insert the approved spare and confirm it is detected and rebuilding.',
      'Record the new serial on the asset record and keep the removed drive for the warranty check.',
    ],
  },
  'Storage Pod 5.0': {
    docId: 'doc:pod5',
    title: 'Powered-down drive replacement',
    steps: [
      'Confirm the drive serial and its row/column position in the asset record.',
      'Book a maintenance window — this chassis must be powered down to replace a drive.',
      'Check redundancy health, then drain the pod from the storage console.',
      'Power down the pod, slide it out, and open the lid.',
      'Replace the drive at the recorded row/column with the approved spare.',
      'Close, power on, and confirm the pod rejoins and the rebuild starts.',
    ],
  },
}

const DOCS: Record<string, Omit<Source, 'id'>> = {
  'doc:pod6': {
    kind: 'doc',
    title: 'Storage Pod 6.0 — Hot-swap drive replacement',
    meta: 'Maintenance guide (sample) · §3.2',
    excerpt:
      'Pod 6.0 chassis support hot-swap replacement. Before releasing a bay latch, confirm the redundancy group reports healthy and mark the drive as failing in the console. Allow 30 seconds for spin-down before removal.',
  },
  'doc:pod5': {
    kind: 'doc',
    title: 'Storage Pod 5.0 — Powered-down drive replacement',
    meta: 'Maintenance guide (sample) · §2.4',
    excerpt:
      'Pod 5.0 chassis do not support hot-swap. Drain the pod and power it down before opening the lid. Drives are addressed by row and column; confirm the position against the asset record.',
  },
  'doc:prereq': {
    kind: 'doc',
    title: 'Pre-replacement checklist',
    meta: 'Maintenance guide (sample) · §1.1',
    excerpt:
      'Before any drive replacement: (1) verify redundancy is healthy, (2) reserve an approved spare of matching model or approved equivalent capacity, (3) check warranty status before disposing of the removed drive, (4) record the chassis type.',
  },
  'doc:smart': {
    kind: 'doc',
    title: 'SMART attribute reference',
    meta: 'Reference notes (sample) · Attributes 5, 197, 198, 199',
    excerpt:
      'Attribute 197 counts sectors waiting to be remapped after read failures. Attribute 5 counts sectors already remapped to spare areas. Attribute 198 counts sectors that could not be corrected during offline scans. Attribute 199 counts interface CRC errors on the host link.',
  },
  'doc:shap': {
    kind: 'doc',
    title: 'Reading model explanations',
    meta: 'DrivePulse documentation · SHAP',
    excerpt:
      'SHAP values describe how much each input moved the model score away from its baseline for this drive. They explain the model’s output, not the physical failure mechanism.',
  },
  'doc:rma': {
    kind: 'doc',
    title: 'Warranty claim (RMA) guide',
    meta: 'Maintenance guide (sample) · §5.1',
    excerpt:
      'Drives within warranty should be retained after removal and logged for a vendor claim. Expired drives follow the secure-disposal process.',
  },
  'doc:crc': {
    kind: 'doc',
    title: 'Interface error triage',
    meta: 'Maintenance guide (sample) · §4.3',
    excerpt:
      'Rising CRC errors with stable media attributes often originate in cabling or the backplane connector. Reseat the drive and inspect the connector before scheduling media replacement.',
  },
}

export function getSource(id: string, c: DemoCase): Source {
  if (DOCS[id]) return { id, ...DOCS[id] }
  const dates = windowDates(c.analysisDate)
  switch (id) {
    case 'tel':
      return {
        id,
        kind: 'telemetry',
        title: `SMART telemetry — ${c.serial}`,
        meta: `Historical · ${formatDate(dates[0])} → ${formatDate(dates[dates.length - 1])} · 30 daily rows`,
        excerpt: `Backblaze Drive Stats snapshot for ${c.vendor} ${c.model}. Attributes 5, 9, 194, 197, 198, 199 (raw values).`,
      }
    case 'score':
      return {
        id,
        kind: 'model',
        title: `Model score — ${c.serial}`,
        meta: `Prepared output · ${formatDate(c.analysisDate)}`,
        excerpt: `Score ${c.score.toFixed(2)} against an alert threshold of ${c.threshold.toFixed(2)}. Baseline ${c.baseValue.toFixed(2)}. Uncalibrated — rank-ordering only.`,
      }
    case 'asset':
      return {
        id,
        kind: 'record',
        title: `Asset record ${c.asset.assetId}`,
        meta: 'Simulated record',
        excerpt: `${c.asset.datacenter} · ${locationLine(c)} · Enclosure: ${c.asset.storageSystem ?? '(empty)'}`,
      }
    case 'inv':
      return {
        id,
        kind: 'record',
        title: `Spare inventory — ${c.model}`,
        meta: 'Simulated record',
        excerpt: c.spare
          ? `${c.spare.qty} approved spare${c.spare.qty === 1 ? '' : 's'} · ${c.spare.location}`
          : 'No inventory entry found for this model.',
      }
    case 'war':
      return {
        id,
        kind: 'record',
        title: `Warranty record — ${c.serial}`,
        meta: 'Simulated record',
        excerpt: c.warranty
          ? `Status: ${c.warranty.status} · Coverage until ${formatDate(c.warranty.until)}`
          : 'No warranty record found for this serial.',
      }
    default:
      return { id, kind: 'doc', title: id, meta: '', excerpt: '' }
  }
}

export const SOURCE_KIND_META: Record<
  Source['kind'],
  { label: string; className: string }
> = {
  telemetry: { label: 'Historical telemetry', className: 'bg-mist text-foreground' },
  model: { label: 'Model output', className: 'bg-mist text-foreground' },
  record: { label: 'Simulated record', className: 'bg-lavender text-foreground' },
  doc: { label: 'Reference doc', className: 'bg-stone text-foreground' },
}
