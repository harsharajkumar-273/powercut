import { useCallback, useEffect, useRef, useState } from 'react'
import type { RunDetail } from '../lib/types'
import { num, seconds, shortSha, timestamp } from '../lib/format'
import { useFile } from '../lib/api'
import { hashParam } from '../lib/route'
import { CodeBlock } from '../components/Code'
import { Empty, ErrorBox, Loading, PageHeader, Panel, RecordTable, Stat } from '../components/ui'
import { StatusPill } from '../components/Status'

function RecoveredSummary({ value }: { value?: (Record<string, string> | null)[] }) {
  if (value === undefined) return <span className="text-ink-faint">—</span>
  if (value.length === 0) return <span className="text-ink-faint">no observation</span>
  const unreadable = value.every((state) => state === null)
  const identical =
    value.length > 1 &&
    new Set(value.map((state) => JSON.stringify(state))).size === 1
  return (
    <span
      className={unreadable ? 'text-fail' : ''}
      title={value.map((state, index) => `attempt ${index + 1}: ${JSON.stringify(state)}`).join('\n')}
    >
      {unreadable ? 'unreadable' : `${value.length} snapshot${value.length === 1 ? '' : 's'}`}
      {identical && !unreadable ? ' · identical' : ''}
    </span>
  )
}

export function Timeline({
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
  const [selected, setSelected] = useState<number>(0)
  const buttons = useRef<(HTMLButtonElement | null)[]>([])
  const report = detail?.report
  const points = report?.points ?? []
  const trace = report?.trace ?? []

  useEffect(() => {
    // `#/timeline?run=…&pt=<point_id>` opens on that boundary; otherwise start at the first.
    const apply = () => {
      const wanted = hashParam('pt')
      const index = wanted ? points.findIndex((entry) => entry.point_id === wanted) : -1
      setSelected(index >= 0 ? index : 0)
    }
    apply()
    window.addEventListener('hashchange', apply)
    return () => window.removeEventListener('hashchange', apply)
  }, [runId, points.length])

  const source = useFile(runId, 'target/store.py')

  const move = useCallback(
    (delta: number) => {
      if (points.length === 0) return
      const next = Math.max(0, Math.min(points.length - 1, selected + delta))
      setSelected(next)
      buttons.current[next]?.focus()
    },
    [points.length, selected],
  )

  if (!runId) return <Empty title="No run selected">Choose a run to see its persistence operations.</Empty>
  if (error) {
    return (
      <div className="flex flex-col gap-3">
        <PageHeader eyebrow="Timeline" title={runId} />
        <ErrorBox>{error}</ErrorBox>
      </div>
    )
  }
  if (loading && !detail) return <Loading label="Loading trace" />
  if (!report) return <Empty title="No report">This run has no report.json.</Empty>

  const point = points[selected]
  const lost = point?.lost_records ?? []
  const attempts = point?.attempts ?? []

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        eyebrow="Timeline"
        title="Persistence operations, in order"
        description={
          <>
            Every successful syscall that touched storage during one uninterrupted save is a crash boundary.
            This run recorded {num(trace.length)} boundaries and {num(points.length)} tested points
            {' '}(repeats {report.meta?.repeats ?? '—'}). Select a boundary to inspect what survived.
          </>
        }
        actions={<StatusPill status={report.status} size="md" />}
      />

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(280px,340px)_1fr]">
        <Panel
          title="Operations"
          hint={`${trace.length} traced`}
          bodyClassName="!px-0 !py-0"
          actions={
            <span className="num text-[11px] text-ink-faint">↑ ↓ to move</span>
          }
        >
          <ol className="max-h-[560px] overflow-y-auto" role="list">
            {trace.map((event, index) => {
              const related = points.find((candidate) => candidate.index === index + 1)
              const active = index === selected
              return (
                <li key={`${event.index ?? index}-${event.op}-${index}`}>
                  <button
                    ref={(element) => {
                      buttons.current[index] = element
                    }}
                    type="button"
                    tabIndex={active ? 0 : -1}
                    aria-pressed={active}
                    onClick={() => setSelected(index)}
                    onKeyDown={(keyboard) => {
                      if (keyboard.key === 'ArrowDown') {
                        keyboard.preventDefault()
                        move(1)
                      } else if (keyboard.key === 'ArrowUp') {
                        keyboard.preventDefault()
                        move(-1)
                      } else if (keyboard.key === 'Home') {
                        keyboard.preventDefault()
                        setSelected(0)
                        buttons.current[0]?.focus()
                      } else if (keyboard.key === 'End') {
                        keyboard.preventDefault()
                        const last = points.length - 1
                        setSelected(Math.max(0, last))
                        buttons.current[Math.max(0, last)]?.focus()
                      }
                    }}
                    className={`flex w-full items-center gap-2.5 border-b border-line/60 px-3 py-2 text-left transition-colors last:border-b-0 ${
                      active ? 'bg-raised' : 'hover:bg-raised/50'
                    }`}
                  >
                    <span className="num w-[1.4rem] shrink-0 text-right font-mono text-[11px] text-ink-faint">
                      {event.index ?? index + 1}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-baseline gap-1.5">
                        <span className="truncate font-mono text-[11.5px] text-ink">{event.op}</span>
                        {event.line ? (
                          <span className="num shrink-0 font-mono text-[11px] text-ink-faint">L{event.line}</span>
                        ) : null}
                      </span>
                      <span className="block truncate font-mono text-[11px] text-ink-faint">
                        {event.path}
                        {event.bytes !== undefined ? ` · ${event.bytes}B` : ''}
                        {event.offset !== undefined ? ` @${event.offset}` : ''}
                        {event.src ? ` ← ${event.src}` : ''}
                      </span>
                    </span>
                    {related ? <StatusPill status={related.status} /> : <span className="text-[11px] text-ink-faint">—</span>}
                  </button>
                </li>
              )
            })}
            {trace.length === 0 ? (
              <li className="px-3 py-6 text-center text-[11.5px] text-ink-faint">
                no persistence operations were traced in this run
              </li>
            ) : null}
          </ol>
        </Panel>

        {point ? (
          <div className="flex min-w-0 flex-col gap-5">
            <Panel
              title={`Boundary ${point.index}`}
              hint={point.point_id}
              actions={
                <>
                  <StatusPill status={point.status} />
                  <span
                    className={`rounded border px-1.5 py-[1px] text-[11px] ${
                      point.reproducible
                        ? 'border-line bg-raised text-ink-soft'
                        : 'border-warn/40 bg-warn-soft text-warn'
                    }`}
                  >
                    {point.reproducible ? 'reproducible' : 'not reproducible'}
                  </span>
                </>
              }
            >
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                <Stat label="Operation" value={point.event?.op ?? '—'} />
                <Stat label="Source line" value={point.line ? `L${point.line}` : '—'} />
                <Stat label="Attempts" value={num(attempts.length)} />
                <Stat
                  label="Lost records"
                  value={num(lost.length)}
                  tone={lost.length > 0 ? 'fail' : 'pass'}
                />
              </div>

              <div className="mt-3 grid gap-2 border-t border-line pt-3 text-[11.5px] sm:grid-cols-2">
                <div className="flex justify-between gap-2">
                  <span className="label">Path</span>
                  <span className="font-mono text-ink-soft">{point.event?.path ?? '—'}</span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="label">Boundary</span>
                  <span className="font-mono text-ink-soft">
                    {point.boundary?.boundary ?? '—'} · {point.boundary?.signal ?? '—'}
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="label">Phase</span>
                  <span className="font-mono text-ink-soft">{point.event?.phase ?? '—'}</span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="label">Bytes</span>
                  <span className="num font-mono text-ink-soft">
                    {point.event?.bytes ?? '—'}
                    {point.event?.length !== undefined ? ` · len ${point.event.length}` : ''}
                  </span>
                </div>
              </div>

              {point.reason ? (
                <p className="mt-3 rounded border border-fail/30 bg-fail-soft px-2.5 py-1.5 text-[11.5px] leading-relaxed text-fail">
                  {point.reason}
                </p>
              ) : null}

              {lost.length > 0 ? (
                <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                  <span className="label">previously committed, now unrecoverable</span>
                  {lost.map((record) => (
                    <span
                      key={record}
                      className="rounded border border-fail/35 bg-fail-soft px-1.5 py-[1px] font-mono text-[11px] text-fail"
                    >
                      {record}
                    </span>
                  ))}
                </div>
              ) : null}
            </Panel>

            <div className="grid gap-5 md:grid-cols-2">
              <Panel title="Expected after restart" hint="from the scenario contract">
                <div className="flex flex-col gap-2">
                  {(point.expected ?? []).map((state, index) => (
                    <RecordTable key={index} record={state} caption={`allowed state ${index + 1}`} tone="pass" />
                  ))}
                  {(point.expected ?? []).length === 0 ? (
                    <p className="text-[11.5px] text-ink-faint">no expected states recorded</p>
                  ) : null}
                </div>
              </Panel>
              <Panel title="Recovered" hint="what the restarted process observed">
                <div className="flex flex-col gap-2">
                  {(point.recovered ?? []).map((state, index) => (
                    <RecordTable
                      key={index}
                      record={state}
                      caption={`attempt ${index + 1}`}
                      tone={state === null ? 'fail' : 'neutral'}
                    />
                  ))}
                  {(point.recovered ?? []).length === 0 ? (
                    <p className="text-[11.5px] text-ink-faint">no recovery observation recorded</p>
                  ) : null}
                </div>
              </Panel>
            </div>

            <Panel title="Attempts" hint={`${attempts.length} independent SIGKILL attempts`} bodyClassName="!px-0 !py-0">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[620px] border-collapse text-[11.5px]">
                  <thead>
                    <tr className="border-b border-line bg-raised/40 text-left">
                      <th className="label px-3 py-1.5 font-semibold">#</th>
                      <th className="label px-3 py-1.5 font-semibold">Result</th>
                      <th className="label px-3 py-1.5 font-semibold">Signal</th>
                      <th className="label px-3 py-1.5 font-semibold">Recovered</th>
                      <th className="label px-3 py-1.5 font-semibold">Read-only</th>
                      <th className="label px-3 py-1.5 text-right font-semibold">Duration</th>
                    </tr>
                  </thead>
                  <tbody>
                    {attempts.map((attempt, index) => (
                      <tr key={index} className="border-b border-line/60 align-top last:border-b-0">
                        <td className="num px-3 py-1.5 text-ink-faint">{index + 1}</td>
                        <td className="px-3 py-1.5">
                          <div className="flex flex-col gap-1">
                            <StatusPill status={attempt.status} />
                            {attempt.reason ? (
                              <span className="text-[11px] leading-snug text-ink-soft">{attempt.reason}</span>
                            ) : null}
                            {attempt.unreadable || attempt.storage_unreadable ? (
                              <span className="text-[11px] text-fail">storage unreadable</span>
                            ) : null}
                          </div>
                        </td>
                        <td className="px-3 py-1.5 font-mono text-ink-soft">{attempt.signal ?? '—'}</td>
                        <td className="px-3 py-1.5 font-mono text-[11px] text-ink-soft">
                          <RecoveredSummary value={attempt.recovered} />
                        </td>
                        <td className="px-3 py-1.5 font-mono text-ink-soft">{attempt.readonly ?? '—'}</td>
                        <td className="num px-3 py-1.5 text-right text-ink-soft">
                          {attempt.duration_s !== undefined ? seconds(attempt.duration_s, 2) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {attempts.some((attempt) => attempt.errors && attempt.errors.length > 0) ? (
                <details className="border-t border-line px-3 py-2">
                  <summary className="cursor-pointer text-[11px] text-ink-soft">
                    worker stderr ({attempts.reduce((total, attempt) => total + (attempt.errors?.length ?? 0), 0)} lines)
                  </summary>
                  <pre className="mt-2 max-h-64 overflow-auto rounded border border-line bg-raised/40 p-2 font-mono text-[11px] leading-relaxed text-ink-soft">
                    {attempts
                      .flatMap((attempt, index) =>
                        (attempt.errors ?? []).map((error) => `--- attempt ${index + 1} ---\n${error}`),
                      )
                      .join('\n\n')}
                  </pre>
                </details>
              ) : null}
            </Panel>

            <Panel title="Target source" hint="recorded target/store.py">
              {source.error ? (
                <p className="text-[11.5px] text-ink-faint">source not recorded for this run ({source.error})</p>
              ) : (
                <CodeBlock
                  code={source.data?.text}
                  caption="target/store.py"
                  highlight={point.line ? [point.line] : []}
                  emptyLabel={source.loading ? 'loading source…' : 'no source recorded'}
                />
              )}
            </Panel>
          </div>
        ) : (
          <Panel title="Boundary detail">
            <Empty title="No tested boundary at this position">
              This run traced no operations, or the selected point is outside the tested set. The report records{' '}
              {num(points.length)} points.
            </Empty>
          </Panel>
        )}
      </div>

      <p className="text-[11px] text-ink-faint">
        {report.target.name} · sha {shortSha(report.target.source_sha256, 12)} · recorded{' '}
        {timestamp(report.meta?.created_at)}
      </p>
    </div>
  )
}
