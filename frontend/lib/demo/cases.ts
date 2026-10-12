import type { DemoCase, SmartKey } from './types'

export const WINDOW_DAYS = 30

function flat(v: number) {
  return Array.from({ length: WINDOW_DAYS }, () => v)
}

function ramp(from: number, to: number, startDay: number, endDay = WINDOW_DAYS - 1, decimals = 0) {
  const f = 10 ** decimals
  return Array.from({ length: WINDOW_DAYS }, (_, d) => {
    if (d <= startDay) return from
    if (d >= endDay) return to
    const t = (d - startDay) / (endDay - startDay)
    return Math.round((from + (to - from) * t ** 1.15) * f) / f
  })
}

function step(from: number, to: number, day: number) {
  return Array.from({ length: WINDOW_DAYS }, (_, d) => (d >= day ? to : from))
}

function temp(base: number, drift = 0) {
  return Array.from({ length: WINDOW_DAYS }, (_, d) =>
    Math.round(base + Math.sin(d * 0.9) * 1.2 + (drift * d) / (WINDOW_DAYS - 1)),
  )
}

function join(a: number[], b: number[], at: number) {
  return [...a.slice(0, at), ...b.slice(at)]
}

function telemetry(t: Partial<Record<SmartKey, number[]>>): Record<SmartKey, number[]> {
  return {
    smart_5: t.smart_5 ?? flat(0),
    smart_197: t.smart_197 ?? flat(0),
    smart_198: t.smart_198 ?? flat(0),
    smart_199: t.smart_199 ?? flat(0),
    smart_194: t.smart_194 ?? temp(33),
  }
}

export const SMART_LABELS: Record<SmartKey, { short: string; name: string; unit: string }> = {
  smart_5: { short: 'SMART 5', name: 'Reallocated sectors', unit: 'sectors' },
  smart_197: { short: 'SMART 197', name: 'Current pending sectors', unit: 'sectors' },
  smart_198: { short: 'SMART 198', name: 'Offline uncorrectable', unit: 'sectors' },
  smart_199: { short: 'SMART 199', name: 'UDMA CRC errors', unit: 'errors' },
  smart_194: { short: 'SMART 194', name: 'Temperature', unit: '°C' },
}

export const DEMO_CASES: DemoCase[] = [
  {
    id: 'rising-pending',
    label: 'Warning with rising pending sectors',
    blurb: 'Pending sectors climb over two weeks before the alert.',
    serial: 'ZJV2K7Q1',
    model: 'ST12000NM0008',
    vendor: 'Seagate',
    capacity: '12 TB',
    analysisDate: '2023-03-14',
    powerOnHours: 31240,
    score: 0.82,
    threshold: 0.6,
    status: 'alert',
    scoreHistory: ramp(0.11, 0.82, 12, 29, 2),
    telemetry: telemetry({
      smart_197: ramp(0, 24, 15),
      smart_5: ramp(0, 16, 20),
      smart_198: step(0, 4, 24),
      smart_194: temp(34),
    }),
    contributors: [
      { feature: 'smart_197_raw', label: 'Current pending sectors', value: 0.31, observed: '24' },
      { feature: 'smart_198_raw', label: 'Offline uncorrectable', value: 0.14, observed: '4' },
      { feature: 'smart_5_raw', label: 'Reallocated sectors', value: 0.11, observed: '16' },
      { feature: 'smart_9_raw', label: 'Power-on hours', value: 0.05, observed: '31,240 h' },
      { feature: 'smart_194_raw', label: 'Temperature', value: -0.02, observed: '34 °C' },
    ],
    baseValue: 0.23,
    asset: {
      assetId: 'AR-12-0417',
      datacenter: 'DC-West (simulated)',
      rack: 'B-14',
      pod: 'Pod 07',
      bay: 'Bay 23',
      storageSystem: null,
    },
    warranty: { status: 'active', until: '2024-08-31' },
    spare: { qty: 3, location: 'Spares cage A, shelf 2' },
    explainSummary:
      'Current pending sectors rose from 0 to 24 over the last 14 days, and reallocated sectors began climbing about a week later.',
    explainNote:
      'Rising pending sectors usually mean the drive is finding regions it cannot read reliably.',
  },
  {
    id: 'persistent',
    label: 'Persistent warning',
    blurb: 'Score stays above threshold for three weeks; attributes are stable.',
    serial: '8HKX3P2H',
    model: 'HUH721212ALN604',
    vendor: 'HGST',
    capacity: '12 TB',
    analysisDate: '2022-11-02',
    powerOnHours: 48910,
    score: 0.71,
    threshold: 0.6,
    status: 'persistent',
    scoreHistory: join(ramp(0.32, 0.68, 2, 8, 2), ramp(0.68, 0.71, 8, 29, 2), 8),
    telemetry: telemetry({ smart_5: join(ramp(12, 40, 0, 8), flat(40), 8), smart_194: temp(30) }),
    contributors: [
      { feature: 'smart_5_raw', label: 'Reallocated sectors', value: 0.29, observed: '40' },
      { feature: 'smart_9_raw', label: 'Power-on hours', value: 0.12, observed: '48,910 h' },
      { feature: 'smart_197_raw', label: 'Current pending sectors', value: 0.02, observed: '0' },
      { feature: 'smart_194_raw', label: 'Temperature', value: 0.01, observed: '30 °C' },
    ],
    baseValue: 0.27,
    asset: {
      assetId: 'AR-03-1288',
      datacenter: 'DC-West (simulated)',
      rack: 'C-03',
      pod: 'Pod 12',
      bay: 'Bay 41',
      storageSystem: 'Storage Pod 6.0',
    },
    warranty: { status: 'expiring', until: '2023-02-28' },
    spare: { qty: 5, location: 'Spares cage B, shelf 1' },
    explainSummary:
      'The score has stayed above the 0.60 threshold for 21 days. Reallocated sectors jumped to 40 early in the window and have been flat since.',
    explainNote:
      'A flat count is not evidence the drive is healthy — the model still weights the reallocation history and the drive’s age.',
  },
  {
    id: 'incomplete',
    label: 'Incomplete maintenance information',
    blurb: 'Asset, warranty, and spare records are partly missing.',
    serial: 'X0F1A2B3C',
    model: 'MG07ACA14TA',
    vendor: 'Toshiba',
    capacity: '14 TB',
    analysisDate: '2023-06-20',
    powerOnHours: 22870,
    score: 0.77,
    threshold: 0.6,
    status: 'alert',
    scoreHistory: ramp(0.14, 0.77, 18, 29, 2),
    telemetry: telemetry({ smart_197: ramp(0, 9, 20), smart_5: ramp(0, 4, 23), smart_194: temp(36) }),
    contributors: [
      { feature: 'smart_197_raw', label: 'Current pending sectors', value: 0.26, observed: '9' },
      { feature: 'smart_5_raw', label: 'Reallocated sectors', value: 0.13, observed: '4' },
      { feature: 'smart_9_raw', label: 'Power-on hours', value: 0.03, observed: '22,870 h' },
      { feature: 'smart_194_raw', label: 'Temperature', value: 0.02, observed: '36 °C' },
    ],
    baseValue: 0.33,
    asset: {
      assetId: 'AR-07-0093',
      datacenter: 'DC-West (simulated)',
      rack: 'A-07',
      pod: null,
      bay: null,
      storageSystem: null,
    },
    warranty: null,
    spare: null,
    explainSummary:
      'Pending sectors appeared ten days before the analysis date and reached 9; reallocated sectors followed a few days later.',
  },
  {
    id: 'reallocated-jump',
    label: 'Sudden reallocated sector jump',
    blurb: 'Reallocated sectors jump from 2 to 184 in one day.',
    serial: 'ZA1C9F0K',
    model: 'ST8000NM0055',
    vendor: 'Seagate',
    capacity: '8 TB',
    analysisDate: '2022-08-09',
    powerOnHours: 39505,
    score: 0.88,
    threshold: 0.6,
    status: 'alert',
    scoreHistory: join(flat(0.18), ramp(0.18, 0.88, 25, 29, 2), 25),
    telemetry: telemetry({ smart_5: step(2, 184, 26), smart_197: ramp(0, 6, 26), smart_194: temp(35) }),
    contributors: [
      { feature: 'smart_5_raw', label: 'Reallocated sectors', value: 0.44, observed: '184' },
      { feature: 'smart_197_raw', label: 'Current pending sectors', value: 0.09, observed: '6' },
      { feature: 'smart_9_raw', label: 'Power-on hours', value: 0.06, observed: '39,505 h' },
    ],
    baseValue: 0.29,
    asset: {
      assetId: 'AR-09-0552',
      datacenter: 'DC-East (simulated)',
      rack: 'E-09',
      pod: 'Pod 03',
      bay: 'Row 2 · Col 11',
      storageSystem: 'Storage Pod 5.0',
    },
    warranty: { status: 'active', until: '2023-12-31' },
    spare: { qty: 2, location: 'Spares cage E, shelf 4' },
    explainSummary:
      'Reallocated sectors jumped from 2 to 184 on a single day, four days before the analysis date. Pending sectors began to appear afterwards.',
  },
  {
    id: 'uncorrectable',
    label: 'Offline uncorrectable errors',
    blurb: 'Uncorrectable and pending sectors rise together.',
    serial: '9JG4TR2X',
    model: 'WUH721414ALE6L4',
    vendor: 'WDC',
    capacity: '14 TB',
    analysisDate: '2023-01-17',
    powerOnHours: 18620,
    score: 0.79,
    threshold: 0.6,
    status: 'alert',
    scoreHistory: ramp(0.09, 0.79, 16, 29, 2),
    telemetry: telemetry({ smart_198: ramp(0, 12, 18), smart_197: ramp(0, 12, 18), smart_194: temp(32) }),
    contributors: [
      { feature: 'smart_198_raw', label: 'Offline uncorrectable', value: 0.33, observed: '12' },
      { feature: 'smart_197_raw', label: 'Current pending sectors', value: 0.21, observed: '12' },
      { feature: 'smart_9_raw', label: 'Power-on hours', value: -0.03, observed: '18,620 h' },
    ],
    baseValue: 0.28,
    asset: {
      assetId: 'AR-11-0761',
      datacenter: 'DC-West (simulated)',
      rack: 'D-11',
      pod: 'Pod 04',
      bay: 'Bay 07',
      storageSystem: 'Storage Pod 6.0',
    },
    warranty: { status: 'active', until: '2025-04-30' },
    spare: { qty: 1, location: 'Spares cage A, shelf 5' },
    explainSummary:
      'Offline uncorrectable and pending sector counts rose together from day 18, each reaching 12.',
  },
  {
    id: 'temperature',
    label: 'Elevated temperature, low score',
    blurb: 'Temperature drifts up; the score stays below threshold.',
    serial: 'Z300K2LM',
    model: 'ST4000DM000',
    vendor: 'Seagate',
    capacity: '4 TB',
    analysisDate: '2022-07-21',
    powerOnHours: 61330,
    score: 0.34,
    threshold: 0.6,
    status: 'watch',
    scoreHistory: ramp(0.21, 0.34, 0, 29, 2),
    telemetry: telemetry({ smart_194: temp(38, 9) }),
    contributors: [
      { feature: 'smart_9_raw', label: 'Power-on hours', value: 0.11, observed: '61,330 h' },
      { feature: 'smart_194_raw', label: 'Temperature', value: 0.09, observed: '47 °C' },
      { feature: 'smart_5_raw', label: 'Reallocated sectors', value: -0.03, observed: '0' },
    ],
    baseValue: 0.17,
    asset: {
      assetId: 'AR-02-0310',
      datacenter: 'DC-East (simulated)',
      rack: 'F-02',
      pod: 'Pod 19',
      bay: 'Row 1 · Col 4',
      storageSystem: 'Storage Pod 5.0',
    },
    warranty: { status: 'expired', until: '2019-05-31' },
    spare: { qty: 6, location: 'Spares cage E, shelf 1' },
    explainSummary:
      'There is no alert: the score is 0.34, below the 0.60 threshold. Temperature drifted from about 38 °C to 47 °C over the window.',
    explainNote:
      'Temperature is an environmental reading. It may point to airflow at the pod rather than to the drive itself.',
  },
  {
    id: 'crc',
    label: 'Interface CRC errors only',
    blurb: 'CRC errors climb while media attributes stay at zero.',
    serial: 'ZLW0E8T4',
    model: 'ST12000NM001G',
    vendor: 'Seagate',
    capacity: '12 TB',
    analysisDate: '2023-04-05',
    powerOnHours: 14090,
    score: 0.58,
    threshold: 0.6,
    status: 'watch',
    scoreHistory: ramp(0.12, 0.58, 9, 29, 2),
    telemetry: telemetry({ smart_199: ramp(0, 340, 10), smart_194: temp(33) }),
    contributors: [
      { feature: 'smart_199_raw', label: 'UDMA CRC errors', value: 0.27, observed: '340' },
      { feature: 'smart_9_raw', label: 'Power-on hours', value: 0.04, observed: '14,090 h' },
      { feature: 'smart_5_raw', label: 'Reallocated sectors', value: -0.04, observed: '0' },
    ],
    baseValue: 0.31,
    asset: {
      assetId: 'AR-14-0205',
      datacenter: 'DC-West (simulated)',
      rack: 'B-02',
      pod: 'Pod 22',
      bay: 'Bay 15',
      storageSystem: 'Storage Pod 6.0',
    },
    warranty: { status: 'active', until: '2026-01-31' },
    spare: { qty: 4, location: 'Spares cage A, shelf 2' },
    explainSummary:
      'The score is 0.58 — just below threshold. UDMA CRC errors rose to 340 while reallocated, pending, and uncorrectable counts stayed at zero.',
    explainNote:
      'CRC errors are counted on the link between drive and host. The reference guide lists cabling and backplane checks before media replacement.',
  },
  {
    id: 'no-spare',
    label: 'No approved spare in stock',
    blurb: 'A clear alert, but inventory shows zero approved spares.',
    serial: '7JH2KQ9D',
    model: 'HUH721010ALE600',
    vendor: 'HGST',
    capacity: '10 TB',
    analysisDate: '2022-12-12',
    powerOnHours: 35770,
    score: 0.74,
    threshold: 0.6,
    status: 'alert',
    scoreHistory: ramp(0.16, 0.74, 15, 29, 2),
    telemetry: telemetry({ smart_197: ramp(0, 15, 17), smart_5: ramp(0, 6, 19), smart_194: temp(31) }),
    contributors: [
      { feature: 'smart_197_raw', label: 'Current pending sectors', value: 0.24, observed: '15' },
      { feature: 'smart_5_raw', label: 'Reallocated sectors', value: 0.1, observed: '6' },
      { feature: 'smart_9_raw', label: 'Power-on hours', value: 0.05, observed: '35,770 h' },
    ],
    baseValue: 0.35,
    asset: {
      assetId: 'AR-05-0844',
      datacenter: 'DC-West (simulated)',
      rack: 'C-05',
      pod: 'Pod 09',
      bay: 'Bay 30',
      storageSystem: 'Storage Pod 6.0',
    },
    warranty: { status: 'active', until: '2024-03-31' },
    spare: { qty: 0, location: 'Spares cage B, shelf 3' },
    explainSummary:
      'Pending sectors rose to 15 over the last two weeks, with reallocated sectors following.',
  },
  {
    id: 'out-of-warranty',
    label: 'Warranty expired',
    blurb: 'Slow reallocation growth on a drive past warranty.',
    serial: 'ZA27TX0P',
    model: 'ST10000NM0086',
    vendor: 'Seagate',
    capacity: '10 TB',
    analysisDate: '2023-02-08',
    powerOnHours: 44120,
    score: 0.69,
    threshold: 0.6,
    status: 'alert',
    scoreHistory: ramp(0.28, 0.69, 4, 29, 2),
    telemetry: telemetry({ smart_5: ramp(8, 56, 5), smart_194: temp(34) }),
    contributors: [
      { feature: 'smart_5_raw', label: 'Reallocated sectors', value: 0.25, observed: '56' },
      { feature: 'smart_9_raw', label: 'Power-on hours', value: 0.09, observed: '44,120 h' },
      { feature: 'smart_197_raw', label: 'Current pending sectors', value: -0.02, observed: '0' },
    ],
    baseValue: 0.37,
    asset: {
      assetId: 'AR-08-0477',
      datacenter: 'DC-East (simulated)',
      rack: 'E-08',
      pod: 'Pod 01',
      bay: 'Row 3 · Col 2',
      storageSystem: 'Storage Pod 5.0',
    },
    warranty: { status: 'expired', until: '2022-10-31' },
    spare: { qty: 4, location: 'Spares cage E, shelf 2' },
    explainSummary:
      'Reallocated sectors grew steadily from 8 to 56 across the window, with no pending sectors.',
  },
  {
    id: 'cleared',
    label: 'Warning that cleared',
    blurb: 'Score crosses threshold, then falls back below it.',
    serial: '51Q0A7KD',
    model: 'MG08ACA16TA',
    vendor: 'Toshiba',
    capacity: '16 TB',
    analysisDate: '2023-05-30',
    powerOnHours: 9840,
    score: 0.41,
    threshold: 0.6,
    status: 'cleared',
    scoreHistory: join(ramp(0.18, 0.66, 7, 14, 2), ramp(0.66, 0.41, 14, 24, 2), 14),
    telemetry: telemetry({
      smart_197: join(ramp(0, 3, 7, 13), ramp(3, 0, 14, 18), 14),
      smart_5: step(0, 2, 16),
      smart_194: temp(33),
    }),
    contributors: [
      { feature: 'smart_5_raw', label: 'Reallocated sectors', value: 0.06, observed: '2' },
      { feature: 'smart_197_raw', label: 'Current pending sectors', value: -0.05, observed: '0' },
      { feature: 'smart_9_raw', label: 'Power-on hours', value: -0.06, observed: '9,840 h' },
    ],
    baseValue: 0.46,
    asset: {
      assetId: 'AR-13-0629',
      datacenter: 'DC-West (simulated)',
      rack: 'D-13',
      pod: 'Pod 15',
      bay: 'Bay 02',
      storageSystem: 'Storage Pod 6.0',
    },
    warranty: { status: 'active', until: '2027-09-30' },
    spare: { qty: 2, location: 'Spares cage A, shelf 6' },
    explainSummary:
      'The score crossed the threshold mid-window (peak 0.66) and has since dropped to 0.41. Pending sectors returned to 0 and 2 sectors were reallocated.',
    explainNote:
      'Pending sectors that clear and reappear as reallocated usually mean the drive remapped them.',
  },
]

export function getCase(id: string) {
  return DEMO_CASES.find((c) => c.id === id) ?? DEMO_CASES[0]
}

export function windowDates(analysisDate: string) {
  const end = new Date(`${analysisDate}T00:00:00Z`)
  return Array.from({ length: WINDOW_DAYS }, (_, i) => {
    const d = new Date(end)
    d.setUTCDate(end.getUTCDate() - (WINDOW_DAYS - 1 - i))
    return d.toISOString().slice(0, 10)
  })
}

export function formatDate(iso: string) {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

export function locationLine(c: DemoCase) {
  const parts = [c.asset.rack && `Rack ${c.asset.rack}`, c.asset.pod, c.asset.bay].filter(Boolean)
  return parts.length ? parts.join(' · ') : 'Location not recorded'
}

export const STATUS_META: Record<
  DemoCase['status'],
  { label: string; tone: 'danger' | 'warning' | 'neutral' | 'ok' }
> = {
  alert: { label: 'Alert raised', tone: 'danger' },
  persistent: { label: 'Persistent alert', tone: 'warning' },
  watch: { label: 'Below threshold', tone: 'neutral' },
  cleared: { label: 'Alert cleared', tone: 'ok' },
}
