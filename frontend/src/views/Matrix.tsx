import { useCallback, useEffect, useRef, useState } from 'react'
import type { RunDetail } from '../lib/types'
import { num, seconds } from '../lib/format'
import { viewReport } from '../lib/report'
import { Empty, ErrorBox, Loading, PageHeader, Panel, RecordTable, Stat } from '../components/ui'
import { LegendItem, StatusPill } from '../components/Status'

const CELL_TONE: Record<string, string> = {
  pass: 'border-pass/40 bg-pass-soft text-pass hover:border-pass/70',
  fail: 'border-fail/45 bg-fail-soft text-fail hover:border-fail/80',
  unsupported: 'border-warn/40 bg-warn-soft text-warn hover:border-warn/70',
  inconclusive: 'border-warn/30 bg-warn-soft/60 text-warn hover:border-warn/60',
  running: 'border-accent/40 bg-accent-soft text-accent',
}

const STATUS_ORDER = ['pass', 'fail', 'unsupported', 'inconclusive'] as const

export function Matrix({
  detail,
  runId,
  loading,
  error,
}: {
  detail: RunDetail | null
  runId: string | null
  loading: boolean
  error: string | null
}) {
  const [selected, setSelected] = useState(0)
  const gridRef = useRef<HTMLDivElement | null>(null)
  const cellRefs = useRef<(HTMLButtonElement | null)[]>([])
  const report = detail?.report
  const view = report ? viewReport(report) : null
  const points = view?.points ?? []
  const trace = view?.trace ?? []

  useEffect(() => {
    setSelected(0)
  }, [runId])

  const columns = useCallback(() => {
    const grid = gridRef.current
    if (!grid) return 1
    const template = getComputedStyle(grid).gridTemplateColumns
    return Math.max(1, template.split(' ').filter(Boolean).length)
  }, [])

  const focusCell = useCallback((index: number) => {
    const bounded = Math.max(0, Math.min(cellRefs.current.length - 1, index))
    setSelected(bounded)
    cellRefs.current[bounded]?.focus()
  }, [])

  const counts = STATUS_ORDER.reduce<Record<string, number>>((accumulator, status) => {
    accumulator[status] = points.filter((point) => point.status === status).length
    return accumulator
  }, {})

  if (!runId) return <Empty title="No run selected">Choose a run to inspect its crash matrix.</Empty>
  if (error) {
    return (
      <div className="flex flex-col gap-3">
        <PageHeader eyebrow="Crash matrix" title={runId} />
        <ErrorBox>{error}</ErrorBox>
      </div>
    )
  }
  if (loading && !detail) return <Loading label="Loading boundaries" />
  if (!report) return <Empty title="No report">This run has no report.json.</Empty>

  const point = points[selected]

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        eyebrow="Crash matrix"
        title="One crash per persistence boundary"
        description={
          <>
            {num(points.length)} tested boundaries from {num(trace.length)} traced operations, each killed with{' '}
            {view?.fault.signal ?? 'the crash model'} and restarted {report.meta?.repeats ?? '—'} times. A boundary fails when the
            restarted process can no longer honour the contract. Use the arrow keys or Tab to move between cells.
          </>
        }
        actions={<StatusPill status={report.status} size="md" />}
      />

      <Panel
        title="Boundaries"
        hint={`${report.target.name} · ${view?.scenario.name ?? '—'}`}
        actions={
          <div className="flex flex-wrap items-center gap-3">
            {STATUS_ORDER.map((status) => (
              <LegendItem key={status} status={status} count={counts[status]} />
            ))}
          </div>
        }
      >
        {points.length === 0 ? (
          <Empty title="No boundary was tested">
            This campaign produced no crash points, so there is no matrix to read.
          </Empty>
        ) : (
          <div
            ref={gridRef}
            role="grid"
            aria-label="Crash boundaries"
            className="grid gap-1.5"
            style={{ gridTemplateColumns: 'repeat(auto-fill, 64px)' }}
            onKeyDown={(event) => {
              const step = columns()
              if (event.key === 'ArrowRight') {
                event.preventDefault()
                focusCell(selected + 1)
              } else if (event.key === 'ArrowLeft') {
                event.preventDefault()
                focusCell(selected - 1)
              } else if (event.key === 'ArrowDown') {
                event.preventDefault()
                focusCell(selected + step)
              } else if (event.key === 'ArrowUp') {
                event.preventDefault()
                focusCell(selected - step)
              } else if (event.key === 'Home') {
                event.preventDefault()
                focusCell(0)
              } else if (event.key === 'End') {
                event.preventDefault()
                focusCell(points.length - 1)
              }
            }}
          >
            {points.map((candidate, index) => {
              const active = index === selected
              const tone = CELL_TONE[candidate.status] ?? CELL_TONE.inconclusive
              return (
                <button
                  key={candidate.point_id}
                  ref={(element) => {
                    cellRefs.current[index] = element
                  }}
                  type="button"
                  role="gridcell"
                  tabIndex={active ? 0 : -1}
                  aria-selected={active}
                  aria-label={`Boundary ${candidate.index} ${candidate.event?.op ?? ''} line ${candidate.line ?? '?'} ${candidate.status}`}
                  title={`${candidate.event?.op} · L${candidate.line} · ${candidate.status}`}
                  onClick={() => setSelected(index)}
                  className={`flex aspect-square flex-col items-center justify-center rounded-[5px] border transition-colors ${tone} ${
                    active ? 'ring-2 ring-ink/40 ring-offset-1 ring-offset-surface' : ''
                  }`}
                >
                  <span className="num text-[12px] font-semibold leading-none">{candidate.index}</span>
                  <span className="mt-1 max-w-full truncate px-0.5 font-mono text-[8.5px] uppercase tracking-[0.02em] opacity-80">
                    {candidate.event?.op ?? '—'}
                  </span>
                </button>
              )
            })}
          </div>
        )}

        <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line pt-3">
          <span className="label">Legend</span>
          {STATUS_ORDER.map((status) => (
            <span key={status} className="flex items-center gap-1.5 text-[11px] text-ink-soft">
              <span className={`h-[9px] w-[9px] rounded-[2px] border ${CELL_TONE[status]}`} />
              {status}
            </span>
          ))}
          <span className="ml-auto num text-[11px] text-ink-faint">
            {points.length} cells · {counts.fail ?? 0} data-loss
          </span>
        </div>
      </Panel>

      {point ? (
        <Panel
          title={`Boundary ${point.index} · ${point.event?.op ?? 'operation'}`}
          hint={point.point_id}
          actions={
            <>
              <StatusPill status={point.status} />
              <a
                href={`#/timeline?run=${runId}`}
                className="rounded border border-line bg-surface px-1.5 py-[2px] text-[10.5px] text-ink-soft hover:text-ink"
              >
                open in timeline
              </a>
            </>
          }
        >
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <Stat label="Source line" value={point.line ? `L${point.line}` : '—'} />
            <Stat label="Path" value={point.event?.path ?? '—'} />
            <Stat label="Attempts" value={num(point.attempts.length)} />
            <Stat
              label="Reproducible"
              value={point.reproducible ? 'yes' : 'no'}
              tone={point.reproducible ? 'default' : 'warn'}
            />
            <Stat label="Lost records" value={num(point.lost_records?.length ?? 0)} tone={(point.lost_records?.length ?? 0) > 0 ? 'fail' : 'pass'} />
            <Stat
              label="Slowest attempt"
              value={seconds(Math.max(0, ...point.attempts.map((attempt) => attempt.duration_s ?? 0)), 2)}
            />
          </div>

          {point.reason ? (
            <p className="mt-3 rounded border border-fail/30 bg-fail-soft px-2.5 py-1.5 text-[11.5px] text-fail">
              {point.reason}
            </p>
          ) : null}

          <div className="mt-3 grid gap-4 md:grid-cols-2">
            <div className="flex flex-col gap-2">
              {(point.expected ?? []).map((state, index) => (
                <RecordTable key={index} record={state} caption={`allowed state ${index + 1}`} tone="pass" />
              ))}
            </div>
            <div className="flex flex-col gap-2">
              {(point.recovered ?? []).map((state, index) => (
                <RecordTable
                  key={index}
                  record={state}
                  caption={`recovered · attempt ${index + 1}`}
                  tone={state === null ? 'fail' : 'neutral'}
                />
              ))}
            </div>
          </div>
        </Panel>
      ) : null}
    </div>
  )
}
