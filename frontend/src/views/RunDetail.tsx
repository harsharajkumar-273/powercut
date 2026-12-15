import type { CheckRecord, RunDetail as RunDetailData } from '../lib/types'
import { entries, num, recordKey, seconds, shortSha } from '../lib/format'
import { viewReport } from '../lib/report'
import { PageHeader, ErrorBox, Loading, Panel, Tag, RecordTable, Stat, Meter, CopyButton, Empty } from '../components/ui'
import { StatusPill, Verdict } from '../components/Status'
import { InfoRow } from '../components/Icons'

/** Compact UTC stamp for stat cells: 2026-12-15 05:51 (the seconds live in the tooltip-free details). */
function recordedAt(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : `${date.toISOString().slice(0, 16).replace('T', ' ')}Z`
}

const CHECK_ORDER = ['functional', 'acknowledged', 'coverage', 'recovery_readonly', 'seed']

const CHECK_TITLE: Record<string, string> = {
  functional: 'Functional',
  acknowledged: 'Acknowledged contract',
  coverage: 'Coverage',
  recovery_readonly: 'Recovery is read-only',
  seed: 'Seed',
}

function CheckRow({ name, check }: { name: string; check: CheckRecord }) {
  const details: { label: string; value: React.ReactNode }[] = []

  if (name === 'functional') {
    if (check.ack !== undefined) details.push({ label: 'ack', value: check.ack })
    if (check.exit_code !== undefined) details.push({ label: 'exit code', value: check.exit_code })
    if (check.errors?.length) details.push({ label: 'errors', value: `${check.errors.length} worker errors` })
  }
  if (name === 'acknowledged') {
    if (check.reason) details.push({ label: 'reason', value: check.reason })
    if (check.acknowledged !== undefined) details.push({ label: 'acked', value: String(check.acknowledged) })
    if (check.stable !== undefined) details.push({ label: 'stable', value: String(check.stable) })
    if (check.unreadable) details.push({ label: 'storage', value: 'unreadable' })
    if (check.lost_records?.length) details.push({ label: 'lost records', value: check.lost_records.join(', ') })
    const missing = entries(check.missing)
    if (missing.length) details.push({ label: 'missing', value: missing.map(([k]) => k).join(', ') })
    const corrupted = entries(check.corrupted)
    if (corrupted.length) details.push({ label: 'corrupted', value: corrupted.map(([k]) => k).join(', ') })
    const resurrected = entries(check.resurrected)
    if (resurrected.length) details.push({ label: 'resurrected', value: resurrected.map(([k]) => k).join(', ') })
    const unexpected = entries(check.unexpected)
    if (unexpected.length) details.push({ label: 'unexpected', value: unexpected.map(([k]) => k).join(', ') })
  }
  if (name === 'coverage') {
    if (check.changed) details.push({ label: 'changed files', value: check.changed.join(', ') || 'none' })
    if (check.traced) details.push({ label: 'traced paths', value: check.traced.join(', ') || 'none' })
    if (check.gap?.length) details.push({ label: 'gap', value: check.gap.join(', ') })
  }
  if (name === 'recovery_readonly') {
    details.push({ label: 'changed during recovery', value: check.changed?.join(', ') || 'nothing' })
  }
  if (name === 'seed') {
    if (check.files) details.push({ label: 'files', value: check.files.join(', ') })
    if (check.digest) details.push({ label: 'digest', value: shortSha(check.digest, 16) })
  }

  return (
    <div className="border-b border-line/70 py-2.5 first:pt-0 last:border-b-0 last:pb-0">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[12.5px] font-medium text-ink">{CHECK_TITLE[name] ?? name}</span>
        <StatusPill status={check.status} />
      </div>
      {details.length > 0 ? (
        <dl className="mt-1.5 flex flex-col gap-[3px]">
          {details.map((detail) => (
            <div key={detail.label} className="grid grid-cols-[128px_1fr] gap-2">
              <dt className="text-[10.5px] uppercase tracking-[0.06em] text-ink-faint">{detail.label}</dt>
              <dd className="num break-words font-mono text-[11px] text-ink-soft">{detail.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {check.errors?.length ? (
        <pre className="mt-1.5 max-h-32 overflow-auto rounded border border-line bg-raised/50 p-2 font-mono text-[10.5px] leading-relaxed text-fail">
          {check.errors.join('\n\n')}
        </pre>
      ) : null}
    </div>
  )
}

export function RunDetail({
  detail,
  runId,
  loading,
  error,
}: {
  detail: RunDetailData | null
  runId: string | null
  loading: boolean
  error: string | null
}) {
  if (!runId) {
    return <Empty title="No run selected">Pick a run in the sidebar, or start a scan from the overview.</Empty>
  }
  if (error) {
    return (
      <div className="flex flex-col gap-3">
        <PageHeader eyebrow="Run detail" title={runId} />
        <ErrorBox>{error}</ErrorBox>
      </div>
    )
  }
  if (loading && !detail) return <Loading label="Loading run" />
  if (!detail) return <Empty title="No report">/api/runs/{runId} returned nothing.</Empty>

  const view = viewReport(detail.report)
  const report = view.report
  const { counts, checks, timing, scenario, fault, trace, tested, failures } = view
  const extraChecks = Object.keys(checks).filter((name) => !CHECK_ORDER.includes(name))
  const plain = timing.plain_save_s ?? 0
  const traced = timing.traced_save_s ?? 0
  const maxSave = Math.max(plain, traced, 1e-9)

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        eyebrow="Run detail"
        title={`${report.target.name} · ${scenario.name ?? '—'}`}
        description={
          <span className="font-mono text-[11.5px] text-ink-faint">
            {detail.run_id} · {report.target.kind} · {report.target.source_lines} source lines
          </span>
        }
        actions={
          <>
            <a
              href={`#/timeline?run=${detail.run_id}`}
              className="rounded-md border border-line bg-surface px-2.5 py-1 text-[11.5px] text-ink-soft hover:border-line-strong hover:text-ink"
            >
              Timeline
            </a>
            <a
              href={`#/matrix?run=${detail.run_id}`}
              className="rounded-md border border-line bg-surface px-2.5 py-1 text-[11.5px] text-ink-soft hover:border-line-strong hover:text-ink"
            >
              Crash matrix
            </a>
            <StatusPill status={report.status} size="md" />
          </>
        }
      />

      <Panel>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <Verdict status={report.status} detail={report.detail ?? undefined}>
            <span className="text-[12px] text-ink-soft">
              {counts.fail ?? 0} failure{(counts.fail ?? 0) === 1 ? '' : 's'} across {tested} tested
              boundaries
            </span>
          </Verdict>
          {report.meta?.reproduce ? (
            <div className="flex items-center gap-2">
              <code className="rounded border border-line bg-raised px-2 py-1 font-mono text-[10.5px] text-ink-soft">
                {report.meta.reproduce}
              </code>
              <CopyButton value={report.meta.reproduce} />
            </div>
          ) : null}
        </div>

        <div className="mt-4 grid grid-cols-2 gap-4 border-t border-line pt-3.5 sm:grid-cols-4 lg:grid-cols-7">
          <Stat label="Pass" value={num(counts.pass ?? 0)} tone="pass" />
          <Stat label="Fail" value={num(counts.fail ?? 0)} tone="fail" />
          <Stat label="Unsupported" value={num(counts.unsupported ?? 0)} tone="warn" />
          <Stat label="Inconclusive" value={num(counts.inconclusive ?? 0)} tone="warn" />
          <Stat label="Boundaries" value={num(trace.length)} hint="from trace" />
          <Stat label="Wall time" value={report.wall_s === undefined && timing.total_s === null ? '—' : seconds(report.wall_s ?? timing.total_s, 1)} />
          <Stat label="Recorded" value={recordedAt(report.meta?.created_at)} />
        </div>
        {view.countsFromSummary ? (
          <p className="mt-2 text-[10.5px] leading-relaxed text-ink-faint">
            Counts are the statuses Powercut aggregated for this campaign: one per tested boundary plus the
            acknowledged and coverage contract checks ({tested} tested boundaries, {failures.length} failing).
          </p>
        ) : (
          <p className="mt-2 text-[10.5px] leading-relaxed text-warn">
            No campaign summary was recorded for this run ({report.status}), so these counts are per tested
            boundary only.
          </p>
        )}
      </Panel>

      <div className="grid gap-5 lg:grid-cols-[1fr_1fr]">
        <Panel title="Fault model" hint="what was actually interrupted">
          <div className="rounded-md border border-line bg-raised/40 px-3 py-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[13px] font-semibold text-ink">{fault.name}</span>
              <Tag>{fault.signal}</Tag>
              <Tag>{fault.boundary}</Tag>
              {fault.power_loss ? (
                <span className="text-[11px] text-fail">power loss asserted</span>
              ) : (
                <span className="text-[11px] text-ink-soft">not a power-loss model</span>
              )}
            </div>
            <p className="mt-2 text-[11.5px] leading-relaxed text-ink-soft">{fault.note}</p>
            <p className="mt-1.5 text-[11px] leading-relaxed text-ink-faint">
              Process-crash semantics: the interpreter is killed with {fault.signal} at a successful syscall
              boundary and the application is restarted in a fresh process. Page cache and device caches
              survive, so durability against a machine power cut is explicitly out of scope
              {fault.scope ? ` (scope: ${fault.scope})` : ''}.
            </p>
          </div>
          <div className="mt-3">
            <InfoRow label="Source sha256" mono>
              {report.target.source_sha256}
            </InfoRow>
            <InfoRow label="Source lines" mono>
              {report.target.source_lines}
              {report.target.source_bytes ? ` · ${report.target.source_bytes} bytes` : ''}
            </InfoRow>
            <InfoRow label="Contract sha256" mono>
              {scenario.contract_sha256 ?? '—'}
            </InfoRow>
            <InfoRow label="Powercut" mono>
              {report.meta?.powercut_version ?? '—'} · repeats {report.meta?.repeats ?? '—'} ·{' '}
              {report.meta?.command ?? '—'}
            </InfoRow>
          </div>
        </Panel>

        <Panel title="Timing" hint="plain save vs traced save">
          <div className="flex flex-col gap-3">
            <div className="flex flex-col gap-1.5">
              <div className="flex items-baseline justify-between">
                <span className="label">Plain save</span>
                <span className="num font-mono text-[11.5px] text-ink">{seconds(timing.plain_save_s, 4)}</span>
              </div>
              <Meter value={plain} max={maxSave} tone="neutral" />
            </div>
            <div className="flex flex-col gap-1.5">
              <div className="flex items-baseline justify-between">
                <span className="label">Traced save</span>
                <span className="num font-mono text-[11.5px] text-ink">{seconds(timing.traced_save_s, 4)}</span>
              </div>
              <Meter value={traced} max={maxSave} tone="accent" />
            </div>
            <div className="mt-1 grid grid-cols-3 gap-3 border-t border-line/70 pt-2.5">
              <Stat label="Overhead" value={timing.overhead_ratio === null ? '—' : `${timing.overhead_ratio.toFixed(2)}×`} />
              <Stat label="Campaign total" value={timing.total_s === null ? '—' : seconds(timing.total_s, 2)} />
              <Stat label="Boundaries" value={num(trace.length)} />
            </div>
            <div className="mt-1">
              <InfoRow label="Sandbox" mono>
                {report.sandbox?.mode ?? '—'} · {report.sandbox?.detail ?? ''}
              </InfoRow>
              <InfoRow label="Engine image" mono>
                {report.sandbox?.engine_fingerprint ?? '—'}
              </InfoRow>
              <InfoRow label="Image digest" mono>
                {report.sandbox?.image_digest ?? '—'}
              </InfoRow>
              <InfoRow label="Environment" mono>
                python {report.environment?.python ?? '—'} · sqlite {report.environment?.sqlite ?? '—'} ·{' '}
                {report.environment?.machine ?? '—'}
              </InfoRow>
            </div>
          </div>
        </Panel>
      </div>

      <div className="grid gap-5 lg:grid-cols-[1fr_1fr]">
        <Panel title="Contract checks" hint="functional · acknowledged · coverage · recovery · seed">
          {CHECK_ORDER.filter((name) => checks[name]).map((name) => (
            <CheckRow key={name} name={name} check={checks[name]} />
          ))}
          {extraChecks.map((name) => (
            <CheckRow key={name} name={name} check={checks[name]} />
          ))}
        </Panel>

        <Panel title="Scenario" hint={scenario.name ?? '—'}>
          <p className="mb-3 text-[12px] leading-relaxed text-ink-soft">{scenario.notes}</p>
          <div className="flex flex-col gap-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <RecordTable caption="Initial snapshot" record={scenario.initial} />
              <RecordTable caption={`Operation · ${scenario.operation?.kind ?? 'save'}`} record={scenario.operation?.payload} />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <RecordTable caption="Protected records" record={scenario.protected} tone="pass" />
              <RecordTable caption="Deleted records" record={scenario.deleted} tone="warn" />
            </div>
            <div>
              <p className="label mb-1">Allowed recovery states ({scenario.allowed_recovery?.length ?? 0})</p>
              <div className="flex flex-col gap-1.5">
                {(scenario.allowed_recovery ?? []).map((state, index) => (
                  <div
                    key={`${recordKey(state)}-${index}`}
                    className="flex items-start gap-2 rounded border border-line bg-raised/40 px-2 py-1.5"
                  >
                    <span className="num mt-[1px] text-[10px] text-ink-faint">{index + 1}</span>
                    <span className="num font-mono text-[11px] leading-relaxed text-ink-soft">
                      {JSON.stringify(state)}
                    </span>
                  </div>
                ))}
                {(scenario.allowed_recovery ?? []).length === 0 ? (
                  <span className="text-[11.5px] text-ink-faint">no allowed states recorded</span>
                ) : null}
              </div>
            </div>
          </div>
        </Panel>
      </div>
    </div>
  )
}
