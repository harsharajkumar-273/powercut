import { useEffect, useRef, useState } from 'react'
import { api, subscribe } from '../lib/api'
import type { TargetEntry } from '../lib/types'
import { EMPTY_PROGRESS, eventKey, reduceScan, type ScanProgress } from '../lib/scan'
import { expectLabel } from '../lib/format'
import { href } from '../lib/route'
import { StatusPill } from './Status'
import { ErrorBox } from './ui'
import { IconBolt } from './Icons'

const SCENARIOS = ['orders', 'shrink'] as const
const PHASES = ['seed', 'functional', 'discovery', 'crash'] as const

export function ScanPanel({
  targets,
  onFinished,
}: {
  targets: TargetEntry[]
  onFinished: () => void
}) {
  const [target, setTarget] = useState('')
  const [scenario, setScenario] = useState<string>('orders')
  const [jobId, setJobId] = useState<string | null>(null)
  const [progress, setProgress] = useState<ScanProgress>(EMPTY_PROGRESS)
  const [failure, setFailure] = useState<string | null>(null)
  const seen = useRef<Set<string>>(new Set())
  const unsubscribe = useRef<(() => void) | null>(null)

  useEffect(() => {
    if (!target && targets.length > 0) setTarget(targets[0].name)
  }, [target, targets])

  useEffect(() => () => unsubscribe.current?.(), [])

  const start = async () => {
    if (!target) return
    setFailure(null)
    setProgress(EMPTY_PROGRESS)
    seen.current = new Set()
    unsubscribe.current?.()
    try {
      const response = await api.scan({ target, scenario })
      setJobId(response.job_id)
      unsubscribe.current = subscribe(response.job_id, (event) => {
        const key = eventKey(event)
        if (event.event !== 'closed' && seen.current.has(key)) return
        seen.current.add(key)
        setProgress((previous) => reduceScan(previous, event))
        if (event.event === 'complete') onFinished()
      })
    } catch (error) {
      setFailure(error instanceof Error ? error.message : String(error))
    }
  }

  const running = jobId !== null && !progress.closed && !progress.error
  const total = progress.traceCount ?? 0
  const settled = progress.points.filter((point) => point.status && point.status !== 'running').length
  const failed = progress.points.filter((point) => point.status === 'fail').length
  const selectedTarget = targets.find((entry) => entry.name === target)

  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_1fr_auto]">
        <label className="flex min-w-0 flex-col gap-1">
          <span className="label">Target</span>
          <select
            value={target}
            onChange={(event) => setTarget(event.target.value)}
            className="w-full rounded-md border border-line bg-canvas px-2 py-[6px] text-[12px] text-ink focus:border-accent focus:outline-none"
          >
            {targets.length === 0 ? <option value="">no targets in manifest</option> : null}
            {targets.map((entry) => (
              <option key={entry.name} value={entry.name}>
                {entry.name} — {entry.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex min-w-0 flex-col gap-1">
          <span className="label">Scenario</span>
          <select
            value={scenario}
            onChange={(event) => setScenario(event.target.value)}
            className="w-full rounded-md border border-line bg-canvas px-2 py-[6px] text-[12px] text-ink focus:border-accent focus:outline-none"
          >
            {SCENARIOS.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <div className="flex items-end">
          <button
            type="button"
            onClick={() => void start()}
            disabled={running || !target}
            className="flex h-[30px] items-center gap-1.5 rounded-md bg-ink px-3 text-[12px] font-medium text-canvas transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <IconBolt />
            {running ? 'Scanning…' : 'Run a scan'}
          </button>
        </div>
      </div>

      {selectedTarget ? (
        <p className="text-[11px] leading-relaxed text-ink-faint">
          <span className="font-mono text-ink-soft">{selectedTarget.path}</span> · expected verdict: {expectLabel(selectedTarget.expect)} · {selectedTarget.why}
        </p>
      ) : null}

      {failure ? <ErrorBox>{failure}</ErrorBox> : null}
      {progress.error ? <ErrorBox>scan failed: {progress.error}</ErrorBox> : null}

      {jobId ? (
        <div className="rounded-md border border-line">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-raised/50 px-3 py-2">
            {PHASES.map((phase) => {
              const order = PHASES.indexOf(phase)
              const current = progress.phase ? PHASES.indexOf(progress.phase as (typeof PHASES)[number]) : -1
              const done = progress.phase === 'done' || order < current
              const active = progress.phase === phase
              return (
                <span
                  key={phase}
                  className={`flex items-center gap-1.5 text-[11px] ${
                    active ? 'font-medium text-ink' : done ? 'text-ink-soft' : 'text-ink-faint'
                  }`}
                >
                  <span
                    className={`h-[6px] w-[6px] rounded-full ${
                      done ? 'bg-pass' : active ? 'animate-pulse bg-accent' : 'bg-line-strong'
                    }`}
                  />
                  {phase}
                </span>
              )
            })}
            <span className="ml-auto num text-[11px] text-ink-faint">
              {progress.traceCount === null
                ? 'discovering boundaries'
                : `${settled}/${progress.traceCount} boundaries`}
            </span>
          </div>
          <div className="px-3 py-2.5">
            {total > 0 ? (
              <div className="mb-2.5 h-[4px] w-full overflow-hidden rounded-full bg-raised">
                <div
                  className={`h-full rounded-full transition-[width] duration-300 ${failed > 0 ? 'bg-fail' : 'bg-accent'}`}
                  style={{ width: `${Math.min(100, (settled / total) * 100)}%` }}
                />
              </div>
            ) : null}

            <div className="grid grid-cols-2 gap-3 pb-2 sm:grid-cols-4">
              <div>
                <p className="label">Boundaries found</p>
                <p className="num text-[13px]">{progress.traceCount ?? '—'}</p>
              </div>
              <div>
                <p className="label">Crashes resolved</p>
                <p className="num text-[13px]">{settled}</p>
              </div>
              <div>
                <p className="label">Failures</p>
                <p className={`num text-[13px] ${failed > 0 ? 'text-fail' : 'text-ink'}`}>{failed}</p>
              </div>
              <div>
                <p className="label">Trace overhead</p>
                <p className="num text-[13px]">
                  {progress.overhead === null ? '—' : `${progress.overhead.toFixed(2)}×`}
                </p>
              </div>
            </div>

            {progress.coverageGap && progress.coverageGap.length > 0 ? (
              <p className="mb-2 text-[11px] text-warn">
                coverage gap — changed but never traced: {progress.coverageGap.join(', ')}
              </p>
            ) : null}

            {progress.points.length > 0 ? (
              <div className="max-h-[196px] overflow-auto rounded border border-line/70">
                <table className="w-full border-collapse text-[11.5px]">
                  <thead className="sticky top-0 bg-raised text-ink-faint">
                    <tr>
                      <th className="label px-2 py-1 text-left font-semibold">#</th>
                      <th className="label px-2 py-1 text-left font-semibold">Operation</th>
                      <th className="label px-2 py-1 text-left font-semibold">Line</th>
                      <th className="label px-2 py-1 text-left font-semibold">Result</th>
                    </tr>
                  </thead>
                  <tbody>
                    {progress.points.map((point) => (
                      <tr key={`${point.index}-${point.point_id}`} className="border-t border-line/60">
                        <td className="num px-2 py-1 text-ink-faint">{point.index}</td>
                        <td className="px-2 py-1 font-mono text-ink-soft">
                          {point.op ?? '—'}
                          {point.path ? <span className="text-ink-faint"> · {point.path}</span> : null}
                        </td>
                        <td className="num px-2 py-1 text-ink-soft">{point.line ? `L${point.line}` : '—'}</td>
                        <td className="px-2 py-1">
                          <StatusPill status={point.status} pulse={point.status === 'running'} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="py-3 text-center text-[11.5px] text-ink-faint">
                {progress.closed ? 'the scan produced no boundary results' : 'waiting for the first boundary…'}
              </p>
            )}

            {progress.completeRunId ? (
              <div className="mt-2.5 flex flex-wrap items-center gap-2 border-t border-line pt-2.5">
                <StatusPill status={progress.doneStatus ?? undefined} size="md" />
                <span className="text-[11.5px] text-ink-soft">run recorded</span>
                <a
                  href={href('run', progress.completeRunId)}
                  className="rounded-md border border-line bg-surface px-2 py-1 text-[11.5px] font-medium text-ink hover:border-line-strong"
                >
                  Open {progress.completeRunId}
                </a>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  )
}
