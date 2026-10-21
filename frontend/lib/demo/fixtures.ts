import type { DemoDrive, FrontendChatService } from './types'
export const DEMO_DATE = '2026-05-15'
const drives: readonly DemoDrive[] = [
  { driveId: 'fixture-drive-01', serial: 'DEMO-MG07-01', model: 'TOSHIBA MG07ACA14TA', predictionDate: DEMO_DATE, predictionId: 'fixture-prediction-01-20260515', snapshotId: 'fixture-snapshot-01-20260515', flagged: true },
  { driveId: 'fixture-drive-02', serial: 'DEMO-MG08-02', model: 'TOSHIBA MG08ACA16TA', predictionDate: DEMO_DATE, predictionId: 'fixture-prediction-02-20260515', snapshotId: 'fixture-snapshot-02-20260515', flagged: false },
  { driveId: 'fixture-drive-03', serial: 'DEMO-MG08-03', model: 'TOSHIBA MG08ACA16TA', predictionDate: DEMO_DATE, predictionId: 'fixture-prediction-03-20260515', snapshotId: 'fixture-snapshot-03-20260515', flagged: true },
]
export const fixtureChatService: FrontendChatService = {
  listDrives: () => drives,
  async submit({ text, context }) {
    await new Promise(resolve => setTimeout(resolve, 350))
    const source = { id: 'fixture-investigation-guide-v1', title: 'Demo investigation guide — model flags', excerpt: 'Frontend fixture passage, not a retrieved document. A model flag indicates a saved threshold crossing. It is distinct from a recorded failure and does not establish a physical cause. Scores are uncalibrated. This interface has no backend connection.', context: context.map(c => ({ ...c })) }
    const summary = context.length === 0
      ? 'You can ask general questions without selecting a drive. A model flag and a recorded failure are different concepts. An uncalibrated score is not a failure probability.'
      : context.map(c => { const d = drives.find(d => d.predictionId === c.predictionId && d.snapshotId === c.snapshotId); return `${c.serial} (${c.model}), ${c.predictionDate}: ${d?.flagged ? 'model-flagged' : 'not model-flagged'} in this invented frontend fixture. Recorded failure and physical cause are unavailable.` }).join('\n\n')
    return { text: `Frontend demo response to “${text}”\n\n${summary}\n\n${context.length > 1 ? 'This comparison uses only the fixture flag statuses; no telemetry or SHAP evidence is supplied. ' : ''}This is a prepared interface demonstration, not live inference or evidence retrieval. No maintenance action is recommended.`, sources: [source] }
  },
}
