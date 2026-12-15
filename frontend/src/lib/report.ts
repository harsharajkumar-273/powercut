import type { BoundaryPoint, CheckRecord, Report, Scenario, TraceOp } from './types'

/**
 * Reports are written by the engine, and a campaign that could not run (for
 * example `status: unsupported`) may omit `summary`, `checks`, `points` or
 * `trace`. Views read this normalised shape so a partial report renders instead
 * of throwing, and nothing is invented: absent values stay absent.
 */
export interface ReportView {
  report: Report
  target: Report['target']
  fault: Report['fault_model']
  scenario: Scenario
  checks: Record<string, CheckRecord>
  points: BoundaryPoint[]
  trace: TraceOp[]
  counts: Record<string, number>
  /** True when `counts` comes from report.summary rather than being derived from points. */
  countsFromSummary: boolean
  tested: number
  failures: string[]
  timing: {
    plain_save_s: number | null
    traced_save_s: number | null
    total_s: number | null
    overhead_ratio: number | null
  }
}

const EMPTY_FAULT = {
  name: 'unknown',
  signal: 'unknown',
  boundary: 'unknown',
  power_loss: false,
  note: 'the report did not describe a fault model',
}

function countPoints(points: BoundaryPoint[]): Record<string, number> {
  const counts: Record<string, number> = { pass: 0, fail: 0, unsupported: 0, inconclusive: 0 }
  for (const point of points) {
    if (point?.status && point.status in counts) counts[point.status] += 1
  }
  return counts
}

export function viewReport(report: Report): ReportView {
  const points = report.points ?? []
  const summary = report.summary
  const scenario = report.scenario ?? ({ name: '—', notes: 'no scenario recorded' } as Scenario)
  const timing = report.timing
  return {
    report,
    target: report.target ?? { name: '—', kind: '—', source_sha256: '', source_lines: 0 },
    fault: report.fault_model ?? EMPTY_FAULT,
    scenario,
    checks: report.checks ?? {},
    points,
    trace: report.trace ?? [],
    counts: summary?.counts ?? countPoints(points),
    countsFromSummary: Boolean(summary?.counts),
    tested: summary?.tested ?? points.length,
    failures: summary?.failures ?? points.filter((point) => point.status === 'fail').map((point) => point.point_id),
    timing: {
      plain_save_s: timing?.plain_save_s ?? null,
      traced_save_s: timing?.traced_save_s ?? null,
      total_s: timing?.total_s ?? null,
      overhead_ratio: timing?.overhead_ratio ?? null,
    },
  }
}
