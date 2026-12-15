import type { Health, RunRow, TargetEntry } from '../lib/types'
import { expectLabel, num, relative, runStamp, runSuffix, seconds, shortSha, timestamp } from '../lib/format'
import { href } from '../lib/route'
import { PageHeader, Panel, Stat, Empty } from '../components/ui'
import { StatusPill } from '../components/Status'
import { ScanPanel } from '../components/ScanPanel'

function countBy(runs: RunRow[], predicate: (run: RunRow) => boolean): number {
  return runs.filter(predicate).length
}

export function Overview({
  runs,
  targets,
  health,
  onRefresh,
  loading,
}: {
  runs: RunRow[]
  targets: TargetEntry[]
  health: Health | null
  onRefresh: () => void
  loading: boolean
}) {
  const failing = runs.filter((run) => run.status === 'fail')
  const passing = runs.filter((run) => run.status === 'pass')
  const boundaries = runs.reduce((total, run) => total + (run.points ?? 0), 0)
  const failures = runs.reduce((total, run) => total + (run.failures ?? 0), 0)

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        eyebrow="Overview"
        title="Recorded crash campaigns"
        description={
          <>
            Every row is a real persisted run under <span className="font-mono text-[11.5px]">.powercut/runs</span>.
            {health ? (
              <>
                {' '}Sandbox: {health.sandbox.docker.ok ? 'Docker' : 'local'} ({health.sandbox.docker.detail}). Nexus:{' '}
                {health.nexus.ok ? health.nexus.detail : `unavailable — ${health.nexus.detail}`}.
              </>
            ) : null}
          </>
        }
        actions={
          <button
            type="button"
            onClick={onRefresh}
            className="rounded-md border border-line bg-surface px-2.5 py-1 text-[11.5px] text-ink-soft transition-colors hover:border-line-strong hover:text-ink"
          >
            {loading ? 'Refreshing…' : 'Refresh'}
          </button>
        }
      />

      <div className="grid grid-cols-2 gap-4 rounded-lg border border-line bg-surface px-4 py-3 sm:grid-cols-3 lg:grid-cols-5">
        <Stat label="Runs recorded" value={num(runs.length)} />
        <Stat label="Failing runs" value={num(failing.length)} tone={failing.length > 0 ? 'fail' : 'default'} />
        <Stat label="Passing runs" value={num(passing.length)} tone={passing.length > 0 ? 'pass' : 'default'} />
        <Stat label="Boundaries tested" value={num(boundaries)} hint="sum over listed runs" />
        <Stat label="Lost-data boundaries" value={num(failures)} tone={failures > 0 ? 'fail' : 'default'} />
      </div>

      <Panel title="Run a scan" hint="POST /api/scan · live progress over server-sent events">
        <ScanPanel targets={targets} onFinished={onRefresh} />
      </Panel>

      <Panel
        title="Recent runs"
        hint={`${runs.length} shown`}
        bodyClassName="!px-0 !py-0"
        actions={
          <span className="num text-[11px] text-ink-faint">
            {failing.length} fail · {passing.length} pass
          </span>
        }
      >
        {runs.length === 0 ? (
          <div className="p-4">
            <Empty title="No runs recorded yet">
              Start a scan above; Powercut writes a report directory per campaign under{' '}
              <span className="font-mono">.powercut/runs</span>.
            </Empty>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] border-collapse text-[12px]">
              <thead>
                <tr className="border-b border-line bg-raised/40 text-left">
                  <th className="label px-4 py-2 font-semibold">Run</th>
                  <th className="label px-3 py-2 font-semibold">Target</th>
                  <th className="label px-3 py-2 font-semibold">Scenario</th>
                  <th className="label px-3 py-2 font-semibold">Verdict</th>
                  <th className="label px-3 py-2 text-right font-semibold">Boundaries</th>
                  <th className="label px-3 py-2 text-right font-semibold">Failures</th>
                  <th className="label px-3 py-2 text-right font-semibold">Duration</th>
                  <th className="label px-3 py-2 font-semibold">Recorded</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr
                    key={run.run_id}
                    className="group border-b border-line/60 transition-colors last:border-b-0 hover:bg-raised/50"
                  >
                    <td className="px-4 py-2">
                      <a
                        href={href('run', run.run_id)}
                        className="flex flex-col gap-[2px] text-ink focus-visible:outline-offset-2"
                      >
                        <span className="num font-mono text-[11.5px] group-hover:text-accent">
                          {runStamp(run.run_id)}
                        </span>
                        <span className="font-mono text-[10px] text-ink-faint">{runSuffix(run.run_id)}</span>
                      </a>
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex flex-col gap-[2px]">
                        <span className="text-ink">{run.target}</span>
                        <span className="text-[10.5px] text-ink-faint">{run.kind}</span>
                      </div>
                    </td>
                    <td className="px-3 py-2 text-ink-soft">{run.scenario}</td>
                    <td className="px-3 py-2">
                      <StatusPill status={run.status} />
                    </td>
                    <td className="num px-3 py-2 text-right text-ink-soft">{num(run.points)}</td>
                    <td
                      className={`num px-3 py-2 text-right ${run.failures > 0 ? 'font-medium text-fail' : 'text-ink-faint'}`}
                    >
                      {num(run.failures)}
                    </td>
                    <td className="num px-3 py-2 text-right text-ink-soft">{seconds(run.duration_s)}</td>
                    <td className="px-3 py-2" title={timestamp(run.created_at)}>
                      <span className="text-[11px] text-ink-faint">{relative(run.created_at)}</span>
                    </td>
                    <td className="px-3 py-2 text-right">
                      <a
                        href={href('run', run.run_id)}
                        className="inline-flex items-center rounded border border-line bg-surface px-1.5 py-[2px] text-[10.5px] text-ink-soft opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100"
                      >
                        open
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <div className="grid gap-5 lg:grid-cols-[1.35fr_1fr]">
        <Panel title="Targets in the manifest" hint={`${targets.length} fixtures and adapters`}>
          <ul className="flex flex-col divide-y divide-line/60">
            {targets.map((target) => {
              const runCount = countBy(runs, (run) => run.target === target.name)
              return (
                <li key={target.name} className="flex flex-col gap-1 py-2.5 first:pt-0 last:pb-0">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-mono text-[12px] text-ink">{target.name}</span>
                    <span className="flex items-center gap-2">
                      <span className="text-[10.5px] text-ink-faint">expected {expectLabel(target.expect)}</span>
                      <span className="num text-[10.5px] text-ink-faint">{runCount} runs</span>
                    </span>
                  </div>
                  <p className="text-[11px] leading-relaxed text-ink-soft">{target.label} — {target.why}</p>
                </li>
              )
            })}
            {targets.length === 0 ? <li className="py-3 text-[11.5px] text-ink-faint">manifest is empty</li> : null}
          </ul>
        </Panel>

        <Panel title="Sandbox" hint="from /api/health">
          {health ? (
            <div className="flex flex-col gap-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 text-[12px] text-ink">
                  <StatusPill status={health.sandbox.docker.ok ? 'pass' : 'fail'} /> Docker
                </span>
                <span className="truncate font-mono text-[10.5px] text-ink-faint">{health.sandbox.docker.detail}</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 text-[12px] text-ink">
                  <StatusPill status={health.sandbox.local.ok ? 'pass' : 'unsupported'} /> Local tracing
                </span>
                <span className="truncate font-mono text-[10.5px] text-ink-faint">{health.sandbox.local.detail}</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 text-[12px] text-ink">
                  <StatusPill status={health.nexus.ok ? 'pass' : 'fail'} /> Nexus
                </span>
                <span className="truncate font-mono text-[10.5px] text-ink-faint">{health.nexus.detail}</span>
              </div>
              <div className="mt-1 grid grid-cols-2 gap-3 border-t border-line/70 pt-2.5">
                <div>
                  <p className="label">Runs</p>
                  <p className="num text-[13px]">{num(health.runs)}</p>
                </div>
                <div>
                  <p className="label">Benchmarks</p>
                  <p className="num text-[13px]">{num(health.benchmarks)}</p>
                </div>
              </div>
              <div className="flex items-center justify-between gap-2 border-t border-line/70 pt-2">
                <span className="label">Latest source sha</span>
                <span className="font-mono text-[10.5px] text-ink-soft">{shortSha(runs[0]?.source_sha256)}</span>
              </div>
            </div>
          ) : (
            <p className="text-[12px] text-ink-faint">health unavailable</p>
          )}
        </Panel>
      </div>
    </div>
  )
}
