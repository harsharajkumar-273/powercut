import { useEffect, useState } from 'react'
import { api, useApi } from '../lib/api'
import { hashParam } from '../lib/route'
import type { BenchmarkDetail, BenchmarkListRow, BenchmarkSummary } from '../lib/types'
import { headline, normalizeRow, readArms, type NormalizedArm } from '../lib/benchmark'
import { num, seconds, tokens, usd } from '../lib/format'
import { Empty, ErrorBox, Loading, PageHeader, Panel, Stat } from '../components/ui'
import { StatusPill } from '../components/Status'

function show(value: number | null, render: (input: number) => string = (input) => num(input)): string {
  return value === null ? '—' : render(value)
}

function MetricRow({
  label,
  cells,
  hint,
}: {
  label: string
  cells: (string | null)[] // null renders as an em dash
  hint?: string
}) {
  return (
    <tr className="border-b border-line/60 last:border-b-0">
      <td className="px-3 py-1.5">
        <span className="text-[11.5px] text-ink-soft">{label}</span>
        {hint ? <span className="ml-1.5 text-[10px] text-ink-faint">{hint}</span> : null}
      </td>
      {cells.map((cell, index) => (
        <td key={index} className="num px-3 py-1.5 text-right font-mono text-[11.5px] text-ink">
          {cell ?? '—'}
        </td>
      ))}
    </tr>
  )
}

function Comparison({ summary }: { summary: BenchmarkSummary }) {
  const arms = readArms(summary)
  const columns: { key: string; label: string; arm: NormalizedArm | null }[] = [
    { key: 'generated', label: 'Generated', arm: arms.generated },
    { key: 'baseline', label: 'Baseline', arm: arms.baseline },
    { key: 'powercut', label: 'Powercut', arm: arms.powercut },
  ]
  const head = headline(summary)

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <Stat label="Tasks generated" value={show(head?.generated ?? null)} />
        <Stat label="Functional passes" value={show(head?.functional ?? null)} />
        <Stat
          label="Functional rate"
          value={head?.rate == null ? '—' : `${(head.rate * 100).toFixed(1)}%`}
        />
        <Stat
          label="With crash failures"
          value={show(head?.crashFailures ?? null)}
          tone={(head?.crashFailures ?? 0) > 0 ? 'fail' : 'default'}
        />
        {head?.eligible !== null && head?.eligible !== undefined ? (
          <Stat label="Eligible, evaluated" value={show(head.eligible)} />
        ) : (
          <Stat label="Arms recorded" value={String(Object.keys(summary.arms ?? {}).length || '—')} />
        )}
      </div>

      <div className="overflow-x-auto rounded-md border border-line">
        <table className="w-full min-w-[620px] border-collapse text-[11.5px]">
          <thead>
            <tr className="border-b border-line bg-raised/40 text-left">
              <th className="label px-3 py-1.5 font-semibold">Metric</th>
              {columns.map((column) => (
                <th key={column.key} className="label px-3 py-1.5 text-right font-semibold">
                  {column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <MetricRow label="Sample size" hint="rows in this arm" cells={columns.map((c) => show(c.arm?.n ?? null))} />
            <MetricRow label="pass" cells={columns.map((c) => show(c.arm?.pass ?? null))} />
            <MetricRow label="fail" cells={columns.map((c) => show(c.arm?.fail ?? null))} />
            <MetricRow label="unsupported" cells={columns.map((c) => show(c.arm?.unsupported ?? null))} />
            <MetricRow label="inconclusive" cells={columns.map((c) => show(c.arm?.inconclusive ?? null))} />
            <MetricRow
              label="failed boundaries"
              cells={columns.map((c) => show(c.arm?.failedPoints ?? null))}
            />
            <MetricRow label="repaired" cells={columns.map((c) => show(c.arm?.repaired ?? null))} />
            <MetricRow label="regressions" cells={columns.map((c) => show(c.arm?.regressions ?? null))} />
            <MetricRow label="agent turns" cells={columns.map((c) => show(c.arm?.turns ?? null))} />
            <MetricRow
              label="inference time"
              cells={columns.map((c) => show(c.arm?.inferenceS ?? null, (value) => seconds(value, 1)))}
            />
            <MetricRow
              label="verification time"
              cells={columns.map((c) => show(c.arm?.verificationS ?? null, (value) => seconds(value, 1)))}
            />
            <MetricRow label="input tokens" cells={columns.map((c) => show(c.arm?.inputTokens ?? null, tokens))} />
            <MetricRow label="output tokens" cells={columns.map((c) => show(c.arm?.outputTokens ?? null, tokens))} />
            <MetricRow label="cost" cells={columns.map((c) => show(c.arm?.costUsd ?? null, (value) => usd(value, 4)))} />
          </tbody>
        </table>
      </div>
      <p className="text-[10.5px] leading-relaxed text-ink-faint">
        Every cell is read from the recorded results file. Baseline and Powercut differ only in the evidence the
        agent sees; the verifier is the same independent oracle. Cost is the amount the harness recorded for each
        arm, not a billed figure.
      </p>
    </div>
  )
}

function RawRows({ rows }: { rows: BenchmarkDetail['rows'] }) {
  const normalized = rows.map(normalizeRow)
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[900px] border-collapse text-[11.5px]">
        <thead>
          <tr className="border-b border-line bg-raised/40 text-left">
            <th className="label px-3 py-1.5 font-semibold">Task</th>
            <th className="label px-3 py-1.5 font-semibold">Arm</th>
            <th className="label px-3 py-1.5 font-semibold">Functional</th>
            <th className="label px-3 py-1.5 font-semibold">Public</th>
            <th className="label px-3 py-1.5 font-semibold">Held-out</th>
            <th className="label px-3 py-1.5 text-right font-semibold">Failed</th>
            <th className="label px-3 py-1.5 text-right font-semibold">Boundaries</th>
            <th className="label px-3 py-1.5 text-center font-semibold">Repaired</th>
            <th className="label px-3 py-1.5 text-center font-semibold">Regressed</th>
            <th className="label px-3 py-1.5 text-right font-semibold">Turns</th>
            <th className="label px-3 py-1.5 text-right font-semibold">Tokens</th>
            <th className="label px-3 py-1.5 text-right font-semibold">Cost</th>
            <th className="label px-3 py-1.5 font-semibold">Model</th>
          </tr>
        </thead>
        <tbody>
          {normalized.map((row, index) => (
            <tr key={`${row.task}-${row.arm}-${index}`} className="border-b border-line/60 last:border-b-0">
              <td className="px-3 py-1.5 font-mono text-ink">{row.task}</td>
              <td className="px-3 py-1.5 text-ink-soft">{row.arm}</td>
              <td className="px-3 py-1.5 text-ink-soft">
                {row.functional === null ? '—' : row.functional ? 'yes' : 'no'}
              </td>
              <td className="px-3 py-1.5">{row.publicStatus ? <StatusPill status={row.publicStatus} /> : '—'}</td>
              <td className="px-3 py-1.5">
                {row.heldoutStatus ? <StatusPill status={row.heldoutStatus} /> : <span className="text-ink-faint">—</span>}
              </td>
              <td className={`num px-3 py-1.5 text-right ${(row.failed ?? 0) > 0 ? 'text-fail' : 'text-ink-faint'}`}>
                {row.failed ?? '—'}
              </td>
              <td className="num px-3 py-1.5 text-right text-ink-soft">{row.boundaries ?? '—'}</td>
              <td className="px-3 py-1.5 text-center text-ink-soft">{row.repaired ? 'yes' : '—'}</td>
              <td className={`px-3 py-1.5 text-center ${row.regression ? 'text-warn' : 'text-ink-soft'}`}>
                {row.regression ? 'yes' : '—'}
              </td>
              <td className="num px-3 py-1.5 text-right text-ink-soft">{row.turns ?? '—'}</td>
              <td className="num px-3 py-1.5 text-right text-ink-soft">
                {row.inputTokens === null && row.outputTokens === null
                  ? '—'
                  : `${tokens(row.inputTokens)} / ${tokens(row.outputTokens)}`}
              </td>
              <td className="num px-3 py-1.5 text-right text-ink-soft">
                {row.costUsd === null ? '—' : usd(row.costUsd, 4)}
              </td>
              <td className="px-3 py-1.5 font-mono text-[10.5px] text-ink-faint">{row.model ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Benchmark() {
  const list = useApi<{ benchmarks: BenchmarkListRow[] }>('/benchmarks', () => api.benchmarks())
  const [selected, setSelected] = useState<string | null>(null)
  const benchmarks = list.data?.benchmarks ?? []

  useEffect(() => {
    if (selected) return
    const requested = hashParam('bench')
    const wanted = benchmarks.find((entry) => entry.run_id === requested)
    if (wanted) setSelected(wanted.run_id)
    else if (benchmarks.length > 0) setSelected(benchmarks[0].run_id)
  }, [benchmarks, selected])

  const detail = useApi<BenchmarkDetail>(selected ? `/benchmarks/${selected}` : null)
  const methodology = detail.data?.summary?.methodology
  const limitations = detail.data?.summary?.limitations ?? []

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        eyebrow="Benchmark"
        title="Baseline vs Powercut"
        description="Paired review of independently generated stores. Nothing here is simulated: the page renders what .powercut/bench-*/results.json recorded."
        actions={
          benchmarks.length > 0 ? (
            <select
              value={selected ?? ''}
              onChange={(event) => {
                setSelected(event.target.value)
                window.location.hash = `#/benchmark?bench=${encodeURIComponent(event.target.value)}`
              }}
              aria-label="Select benchmark run"
              className="max-w-full rounded-md border border-line bg-surface px-2 py-1 font-mono text-[11px] text-ink"
            >
              {benchmarks.map((benchmark) => (
                <option key={benchmark.run_id} value={benchmark.run_id}>
                  {benchmark.run_id} · {benchmark.tasks} tasks · {benchmark.status}
                </option>
              ))}
            </select>
          ) : null
        }
      />

      {list.error ? <ErrorBox>Cannot read benchmarks: {list.error}</ErrorBox> : null}
      {list.loading && !list.data ? <Loading label="Loading benchmarks" /> : null}

      {list.data && benchmarks.length === 0 ? (
        <Panel title="No benchmark has been run yet">
          <Empty title="No benchmark has been run yet">
            <p>
              There is no <span className="font-mono">.powercut/bench-*/results.json</span> on this machine, so there
              are no sample sizes, pass rates or per-task rows to show. Run one with{' '}
              <code className="rounded border border-line bg-raised px-1.5 py-[1px] font-mono text-[11px]">
                .venv/bin/python -m powercut benchmark --limit 5 --turns 2
              </code>
              .
            </p>
            <p className="mt-2 text-ink-faint">
              This view reports nothing until a real run exists — no placeholder numbers.
            </p>
          </Empty>
        </Panel>
      ) : null}

      {benchmarks.length > 0 ? (
        <>
          <Panel
            title="Recorded run"
            hint={selected ?? ''}
            actions={
              detail.data ? (
                <span className="flex items-center gap-2 text-[11px] text-ink-faint">
                  <span className="font-mono">{detail.data.status}</span>
                  {detail.data.spent_usd !== null && detail.data.spent_usd !== undefined ? (
                    <span className="num">spent {usd(detail.data.spent_usd, 4)}</span>
                  ) : null}
                </span>
              ) : null
            }
          >
            {detail.error ? <ErrorBox>Cannot read this benchmark: {detail.error}</ErrorBox> : null}
            {detail.loading && !detail.data ? <Loading label="Loading results" /> : null}
            {detail.data ? (
              <div className="flex flex-col gap-4">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <Stat label="Status" value={detail.data.status} />
                  <Stat label="Task limit" value={num(detail.data.limit)} />
                  <Stat label="Review turns" value={num(detail.data.turns)} />
                  <Stat label="Raw rows" value={num(detail.data.rows.length)} />
                </div>
                {detail.data.summary ? (
                  <Comparison summary={detail.data.summary} />
                ) : (
                  <p className="text-[11.5px] text-ink-faint">
                    This benchmark has no summary yet (status {detail.data.status}).
                  </p>
                )}
              </div>
            ) : null}
          </Panel>

          {detail.data && detail.data.rows.length > 0 ? (
            <Panel title="Per-task rows" hint={`${detail.data.rows.length} rows`} bodyClassName="!px-0 !py-0">
              <RawRows rows={detail.data.rows} />
            </Panel>
          ) : null}

          {limitations.length > 0 || methodology ? (
            <div className="grid gap-5 md:grid-cols-2">
              {methodology ? (
                <Panel title="Methodology" hint="from the results file">
                  <ul className="flex flex-col gap-1.5">
                    {Object.entries(methodology).map(([key, value]) => (
                      <li key={key} className="grid grid-cols-[150px_1fr] gap-2 border-b border-line/60 pb-1.5 last:border-b-0">
                        <span className="label pt-[2px]">{key.replace(/_/g, ' ')}</span>
                        <span className="text-[11.5px] leading-relaxed text-ink-soft">
                          {typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean'
                            ? String(value)
                            : JSON.stringify(value)}
                        </span>
                      </li>
                    ))}
                  </ul>
                </Panel>
              ) : null}
              {limitations.length > 0 ? (
                <Panel title="Limitations recorded by the run">
                  <ul className="flex flex-col gap-1.5">
                    {limitations.map((line) => (
                      <li key={line} className="flex gap-2 text-[11.5px] leading-relaxed text-ink-soft">
                        <span className="mt-[7px] h-[3px] w-[3px] shrink-0 rounded-full bg-ink-faint" />
                        {line}
                      </li>
                    ))}
                  </ul>
                </Panel>
              ) : null}
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  )
}
