import { useMemo } from 'react'
import { useFile } from '../lib/api'
import { href, navigate } from '../lib/route'
import type { AgentFile, RunDetail, RunRow } from '../lib/types'
import { num, seconds, shortSha, usd } from '../lib/format'
import { CopyButton, Empty, Loading, Panel, Tag } from '../components/ui'
import { CodeBlock } from '../components/Code'

/**
 * The guided story: one scroll from "its own tests pass" to "the fix is verified".
 *
 * Every figure is read from the selected run's report, its repair summary and the
 * artifacts beside them. Nothing is written for the demo, and a run without a repair
 * says so instead of hiding the last two steps.
 */
export function Story({
  detail,
  runId,
  runs,
  loading,
  error,
}: {
  detail: RunDetail | null
  runId: string | null
  runs: RunRow[]
  loading: boolean
  error: string | null
}) {
  const report = detail?.report
  const source = useFile(runId, 'target/store.py')

  // Prefer a run that actually tells the whole story: failing, with a verified repair.
  const stories = useMemo(() => {
    const withRepair = runs.filter((row) => row.has_repair && row.status === 'fail')
    const failing = runs.filter((row) => row.status === 'fail')
    return withRepair.length > 0 ? withRepair : failing
  }, [runs])

  const iterations = useMemo(() => {
    const found = new Set<number>()
    for (const artifact of detail?.artifacts ?? []) {
      const match = /^repair\/iteration-(\d+)\//.exec(artifact)
      if (match) found.add(Number(match[1]))
    }
    return [...found].sort((left, right) => left - right)
  }, [detail])

  const firstAgent = useFile(runId, iterations.length > 0 ? `repair/iteration-${iterations[0]}/agent.json` : null)
  const agentFile = useMemo(() => {
    if (!firstAgent.data) return null
    try {
      return JSON.parse(firstAgent.data.text) as AgentFile
    } catch {
      return null
    }
  }, [firstAgent.data])

  const candidates = detail?.repair?.candidates ?? []
  const verifiedCandidate = candidates.find((candidate) => candidate.verified) ?? null
  const repairedSource = useFile(
    runId,
    verifiedCandidate ? `repair/iteration-${verifiedCandidate.iteration}/store.py` : null,
  )

  if (!runId) return <Empty title="No run recorded">Run a campaign first.</Empty>
  if (error) return <Empty title="Could not load the run">{error}</Empty>
  if (loading && !detail) return <Loading label="Loading the campaign" />
  if (!report) return <Empty title="No report">This run has no report.json.</Empty>

  const fatal = (report.points ?? []).find((point) => point.status === 'fail') ?? null
  const failing = (report.summary?.failures ?? []).length
  const tested = report.points?.length ?? 0
  const lost = fatal?.lost_records ?? []
  const functional = report.checks?.functional
  const sourceLines = (source.data?.text ?? '').split('\n')

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <span className="label">Powercut · the whole claim in one screen</span>
        <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.02em] text-ink">
          {report.target.name} passed a functional round-trip test and lost{' '}
          {lost.length || failing} committed {lost.length === 1 || failing === 1 ? 'record' : 'records'}{' '}
          when one save was interrupted
        </h1>
        <div className="flex flex-wrap items-center gap-2 text-[11.5px] text-ink-faint">
          <span className="font-mono text-[11.5px]">{runId}</span>
          <Tag>{report.target.kind}</Tag>
          <Tag>{report.scenario?.name ?? '—'}</Tag>
          <Tag>source {shortSha(report.target.source_sha256)}</Tag>
          {report.meta?.reproduce ? <CopyButton value={report.meta.reproduce} label="Reproduce" /> : null}
        </div>
        {stories.length > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-ink-faint">
            <span>Story runs:</span>
            {stories.slice(0, 4).map((row) => (
              <button
                key={row.run_id}
                type="button"
                onClick={() => navigate('story', row.run_id)}
                className={`rounded border px-1.5 py-0.5 font-mono text-[11px] transition-colors ${
                  row.run_id === runId
                    ? 'border-accent/60 bg-accent/10 text-ink'
                    : 'border-line text-ink-faint hover:border-accent/40 hover:text-ink'
                }`}
              >
                {row.target} · {row.scenario ?? '—'}
              </button>
            ))}
          </div>
        ) : null}
      </header>

      <Step
        index={1}
        title="A functional round-trip test passes"
        verdict={functional?.status === 'pass' ? 'pass' : 'warn'}
        verdictLabel={functional?.status === 'pass' ? 'functional pass' : 'no functional pass'}
        note="Ordinary round-trip tests, the kind an agent writes for itself: save, read back, compare."
      >
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Metric label="Functional" value={functional?.status ?? '—'} tone={functional?.status} />
          <Metric label="Acknowledged" value={report.checks?.acknowledged?.status ?? '—'} tone={report.checks?.acknowledged?.status} />
          <Metric label="Plain save" value={seconds(report.timing?.plain_save_s, 3)} />
          <Metric label="Exit code" value={String(functional?.exit_code ?? '—')} />
        </div>
      </Step>

      <Step
        index={2}
        title={`Powercut found ${tested} persistence boundaries and killed it at each one`}
        verdict="neutral"
        verdictLabel={`${tested} boundaries · ${failing} fatal`}
        note="Every boundary is a completed Linux syscall that touches the target's files. Each is replayed in a fresh process and SIGKILLed at that exact point."
      >
        <div className="flex flex-wrap gap-1">
          {(report.points ?? []).map((point) => (
            <button
              key={point.point_id}
              type="button"
              title={`${point.point_id} · ${point.event?.op} · ${point.status}`}
              onClick={() => {
                window.location.hash = `#/timeline?run=${encodeURIComponent(runId)}&pt=${encodeURIComponent(point.point_id)}`
              }}
              className={`h-7 w-7 rounded-sm border font-mono text-[11px] transition-colors ${
                point.status === 'fail'
                  ? 'border-fail/60 bg-fail/20 text-fail'
                  : point.status === 'pass'
                    ? 'border-pass/40 bg-pass/10 text-pass'
                    : 'border-line bg-surface text-ink-faint'
              }`}
            >
              {point.index}
            </button>
          ))}
        </div>
        <div className="mt-2 grid grid-cols-3 gap-3 text-[11.5px]">
          <Metric label="Passed" value={num(report.summary?.counts?.pass)} />
          <Metric label="Failed" value={num(report.summary?.counts?.fail)} tone={failing ? 'fail' : undefined} />
          <Metric label="Overhead" value={`${num(report.timing?.overhead_ratio, 2)}×`} />
        </div>
      </Step>

      {fatal ? (
        <Step
          index={3}
          title="This is the boundary that loses data"
          verdict="fail"
          verdictLabel={fatal.reason ?? 'committed records lost'}
          note="The kill lands on the completed syscall below. The record is already gone before the application can react."
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded border border-fail/40 bg-fail/5 p-3">
              <div className="label">Interruption point</div>
              <div className="mt-1 font-mono text-[12px] text-ink">
                {fatal.event?.op} · {fatal.event?.path}
              </div>
              <div className="mt-1 text-[11.5px] text-ink-faint">
                line {fatal.line} · {fatal.boundary?.signal ?? 'SIGKILL'} on syscall exit ·{' '}
                {fatal.reproducible ? 'reproducible' : 'not reproducible'}
              </div>
              <div className="mt-3 label">Committed records lost</div>
              <div className="mt-1 flex flex-wrap gap-1">
                {lost.length > 0 ? (
                  lost.map((record) => (
                    <span
                      key={record}
                      className="rounded border border-fail/50 bg-fail/10 px-1.5 py-0.5 font-mono text-[11px] text-fail"
                    >
                      {record}
                    </span>
                  ))
                ) : (
                  <span className="text-[11.5px] text-ink-faint">see the point's recovered state</span>
                )}
              </div>
            </div>
            <div className="rounded border border-line bg-surface p-3">
              <div className="label">Recovered after a fresh restart</div>
              <div className="mt-1 font-mono text-[12px] text-ink">
                {(fatal.recovered ?? []).map((state) => (state ? 'readable' : 'unreadable')).join(' · ') || '—'}
              </div>
              <div className="mt-3 label">The contract allowed</div>
              <div className="mt-1 space-y-1">
                {(fatal.expected ?? []).map((state, index) => (
                  <div key={index} className="font-mono text-[11px] text-ink-faint">
                    {(index === 0 ? 'old ' : 'new ') +
                      JSON.stringify(state).replace(/[{}"]/g, ' ').trim()}
                  </div>
                ))}
              </div>
            </div>
          </div>
          {sourceLines.length > 1 ? (
            <div className="mt-3">
              <div className="label mb-1">Target source, failing line highlighted</div>
              <CodeBlock code={source.data?.text} highlight={[fatal.line as number]} />
            </div>
          ) : null}
        </Step>
      ) : (
        <Step
          index={3}
          title="No boundary lost data in this run"
          verdict="pass"
          verdictLabel="every boundary passed"
          note="Pick a failing run above to see the defect this project exists to find."
        >
          <div className="text-[12px] text-ink-faint">
            {(report.points ?? []).length} boundaries, {(report.summary?.failures ?? []).length} failures.
          </div>
        </Step>
      )}

      <Step
        index={4}
        title={
          candidates.length > 0
            ? `A Nexus agent saw the counterexample and proposed ${candidates.length === 1 ? 'one patch' : `${candidates.length} patches`}`
            : 'No repair recorded for this run'
        }
        verdict={verifiedCandidate ? 'pass' : candidates.length > 0 ? 'warn' : 'neutral'}
        verdictLabel={
          verifiedCandidate
            ? `verified at iteration ${verifiedCandidate.iteration}`
            : candidates.length > 0
              ? 'no candidate verified'
              : 'repair not run'
        }
        note={
          candidates.length > 0
            ? 'The agent received the failing boundary, the lost records and the expected state. It never saw the held-out scenario, and in oneshot mode it has no tools.'
            : 'Run `powercut repair <run-id>` to let the Nexus agent attempt it; this screen fills in from the recorded artifacts.'
        }
      >
        {candidates.length > 0 ? (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Metric label="Iterations" value={String(detail?.repair?.iterations ?? candidates.length)} />
              <Metric label="Verified" value={detail?.repair?.verified ? 'yes' : 'no'} tone={detail?.repair?.verified ? 'pass' : 'warn'} />
              <Metric label="Inference" value={usd(detail?.repair?.spent_usd)} />
              <Metric label="Model alias" value={agentFile?.model_reported ?? 'auto'} />
            </div>
            <div className="mt-3 flex flex-col gap-1.5">
              {candidates.map((candidate) => (
                <div
                  key={candidate.iteration}
                  className="flex flex-wrap items-center justify-between gap-2 rounded border border-line bg-surface px-2.5 py-1.5"
                >
                  <div className="flex items-center gap-2 text-[11.5px]">
                    <span className="font-mono text-ink-faint">iteration {candidate.iteration}</span>
                    <Tag title="public scenario verdict">{candidate.public.status}</Tag>
                    <Tag title="held-out scenario verdict">
                      held-out {candidate.heldout?.status ?? 'not run'}
                    </Tag>
                  </div>
                  <button
                    type="button"
                    onClick={() => navigate('repair', runId)}
                    className="text-[11px] text-accent hover:underline"
                  >
                    {candidate.verified ? 'verified' : 'rejected'} · open diff
                  </button>
                </div>
              ))}
            </div>
          </>
        ) : (
          <button
            type="button"
            onClick={() => navigate('run', runId)}
            className="text-[11.5px] text-accent hover:underline"
          >
            Open the run detail for the counterexample
          </button>
        )}
      </Step>

      <Step
        index={5}
        title={verifiedCandidate ? 'The fix, verified independently' : 'Verification outcome'}
        verdict={detail?.repair?.verified ? 'pass' : 'neutral'}
        verdictLabel={detail?.repair?.verified ? 'Powercut accepted the patch' : 'not verified'}
        note="A patch is accepted only when the same deterministic boundaries pass on the repaired source and the held-out scenario passes too."
      >
        {verifiedCandidate && repairedSource.data ? (
          <div className="grid gap-3 lg:grid-cols-2">
            <div>
              <div className="label mb-1">Original</div>
              <CodeBlock code={source.data?.text} highlight={fatal ? [fatal.line as number] : []} />
            </div>
            <div>
              <div className="label mb-1">Verified repair</div>
              <CodeBlock code={repairedSource.data.text} />
            </div>
          </div>
        ) : (
          <div className="text-[12px] text-ink-faint">
            No verified repair is recorded for this run, so there is nothing to compare.
            {fatal ? ' The failure above still stands.' : ''}
          </div>
        )}
        <div className="mt-3 flex flex-wrap gap-2">
          <LinkButton label="Crash matrix" onClick={() => navigate('matrix', runId)} />
          <LinkButton label="Timeline" onClick={() => navigate('timeline', runId)} />
          <LinkButton label="Repair workspace" onClick={() => navigate('repair', runId)} />
          <LinkButton label="Before / after" onClick={() => navigate('compare', runId)} />
          <LinkButton label="Benchmark" onClick={() => navigate('benchmark')} />
        </div>
      </Step>

      <Panel title="Where the rest of the evidence lives">
        <div className="flex flex-col gap-1.5 text-[11.5px] text-ink-faint">
          <a className="text-accent hover:underline" href={href('overview')}>
            Every recorded campaign, with verdicts and durations
          </a>
          <span>
            Committed evidence bundle: <span className="font-mono">evidence/</span> (reports, repair
            artifacts, benchmark rows, pooled figures). Documentation:{' '}
            <span className="font-mono">docs/</span>.
          </span>
        </div>
      </Panel>
    </div>
  )
}

function Step({
  index,
  title,
  verdict,
  verdictLabel,
  note,
  children,
}: {
  index: number
  title: string
  verdict: 'pass' | 'fail' | 'warn' | 'neutral'
  verdictLabel: string
  note: string
  children: React.ReactNode
}) {
  const tone =
    verdict === 'pass'
      ? 'border-pass/40'
      : verdict === 'fail'
        ? 'border-fail/50'
        : verdict === 'warn'
          ? 'border-warn/40'
          : 'border-line'
  const chip =
    verdict === 'pass'
      ? 'bg-pass/10 text-pass border-pass/40'
      : verdict === 'fail'
        ? 'bg-fail/10 text-fail border-fail/40'
        : verdict === 'warn'
          ? 'bg-warn/10 text-warn border-warn/40'
          : 'bg-surface text-ink-faint border-line'
  return (
    <section className={`rounded-lg border ${tone} bg-surface p-4`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-6 w-6 items-center justify-center rounded-full border border-line font-mono text-[11px] text-ink-faint">
            {index}
          </span>
          <div>
            <h2 className="text-[15px] font-medium leading-snug text-ink">{title}</h2>
            <p className="mt-0.5 max-w-3xl text-[11.5px] leading-relaxed text-ink-faint">{note}</p>
          </div>
        </div>
        <span className={`rounded border px-2 py-0.5 text-[11px] uppercase tracking-wide ${chip}`}>
          {verdictLabel}
        </span>
      </div>
      <div className="mt-3">{children}</div>
    </section>
  )
}

function Metric({
  label,
  value,
  tone,
}: {
  label: string
  value: string
  tone?: string | null
}) {
  const colour =
    tone === 'pass' ? 'text-pass' : tone === 'fail' ? 'text-fail' : tone === 'warn' ? 'text-warn' : 'text-ink'
  return (
    <div>
      <div className="label">{label}</div>
      <div className={`mt-0.5 font-mono text-[13px] ${colour}`}>{value}</div>
    </div>
  )
}

function LinkButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded border border-line px-2 py-1 text-[11px] text-ink-faint transition-colors hover:border-accent/40 hover:text-ink"
    >
      {label}
    </button>
  )
}
