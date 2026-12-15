import type { ScanEvent } from './types'

/** Live progress state for one scan job, built only from streamed events. */
export interface ScanProgress {
  phase: string | null
  traceCount: number | null
  overhead: number | null
  points: {
    index: number
    point_id: string
    op?: string
    path?: string
    line?: number
    status?: string
    lost?: number
  }[]
  completeRunId: string | null
  error: string | null
  doneStatus: string | null
  coverageGap: string[] | null
  closed: boolean
}

export const EMPTY_PROGRESS: ScanProgress = {
  phase: null,
  traceCount: null,
  overhead: null,
  points: [],
  completeRunId: null,
  error: null,
  doneStatus: null,
  coverageGap: null,
  closed: false,
}

/**
 * Fold one SSE frame into the progress state. Frames are the ones emitted by
 * powercut/engine/runner.py plus the job wrapper's `complete`/`error`/`closed`.
 */
export function reduceScan(previous: ScanProgress, event: ScanEvent): ScanProgress {
  const next: ScanProgress = { ...previous, points: previous.points }
  switch (event.event) {
    case 'phase':
      next.phase = event.phase ?? previous.phase
      break
    case 'trace':
      next.traceCount = event.count ?? null
      next.overhead = event.overhead_ratio ?? null
      break
    case 'warning':
      next.coverageGap = event.coverage_gap ?? null
      break
    case 'point.start':
      if (previous.points.some((point) => point.index === event.index)) break
      next.points = [
        ...previous.points,
        {
          index: event.index ?? previous.points.length + 1,
          point_id: event.point_id ?? '',
          op: event.op,
          path: event.path,
          line: event.line,
          status: 'running',
        },
      ]
      break
    case 'point.result': {
      const existing = previous.points.findIndex((point) => point.index === event.index)
      const update = {
        index: event.index ?? -1,
        point_id: event.point_id ?? '',
        status: event.status,
        lost: event.lost_records,
      }
      next.points =
        existing >= 0
          ? previous.points.map((point, position) =>
              position === existing ? { ...point, ...update } : point,
            )
          : [...previous.points, update]
      break
    }
    case 'done':
      next.doneStatus = event.status ?? null
      next.phase = 'done'
      break
    case 'complete':
      next.completeRunId = event.run_id ?? null
      next.closed = true
      break
    case 'error':
      next.error = event.detail ?? 'unknown error'
      next.closed = true
      break
    case 'closed':
      next.closed = true
      break
  }
  return next
}

/** Stable identity for a streamed frame, so a replayed backlog is not applied twice. */
export function eventKey(event: ScanEvent): string {
  return [
    event.event,
    event.phase ?? '',
    event.index ?? '',
    event.point_id ?? '',
    event.count ?? '',
    event.run_id ?? '',
    event.status ?? '',
  ].join('|')
}
