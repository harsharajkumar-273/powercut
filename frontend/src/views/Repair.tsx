import { useEffect, useMemo, useState } from 'react'
import type { AgentFile, RepairCandidate, RunDetail, VerificationArm, VerificationFile } from '../lib/types'
import { useFile } from '../lib/api'
import { hashParam } from '../lib/route'
import { milliseconds, num, seconds, shortSha, tokens, usd } from '../lib/format'
import { CodeBlock, DiffView } from '../components/Code'
import { CopyButton, Empty, ErrorBox, Loading, PageHeader, Panel, Stat, Tag } from '../components/ui'
import { StatusPill } from '../components/Status'
import { InfoRow } from '../components/Icons'

type Tab = 'patch' | 'prompt' | 'source'

function VerificationCard({ label, arm, runId }: { label: string; arm: VerificationArm | null; runId: string | null }) {
  if (!arm) {
    return (
      <div className="rounded-md border border-dashed border-line px-3 py-2.5 text-[11.5px] text-ink-faint">
        {label}: not recorded
      </div>
    )
  }
  return (
    <div className="rounded-md border border-line">
      <div className="flex items-center justify-between gap-2 border-b border-line bg-raised/50 px-2.5 py-1.5">
        <span className="label">{label}</span>
        <StatusPill status={arm.status} />
      </div>
      <div className="px-2.5 py-2">
        <div className="grid grid-cols-2 gap-2">
          <div>
            <p className="label">Boundaries</p>
            <p className="num text-[12px]">{num(arm.boundaries ?? 0)}</p>
          </div>
          <div>
            <p className="label">Failures</p>
            <p className={`num text-[12px] ${(arm.failures?.length ?? 0) > 0 ? 'text-fail' : ''}`}>
              {num(arm.failures?.length ?? 0)}
            </p>
          </div>
          <div>
            <p className="label">Functional</p>
            <p className="num text-[12px]">{arm.functional ?? '—'}</p>
          </div>
          <div>
            <p className="label">Acknowledged</p>
            <p className="num text-[12px]">{arm.acknowledged ?? '—'}</p>
          </div>
        </div>
        {arm.counts ? (
          <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 border-t border-line/70 pt-1.5 text-[10.5px] text-ink-soft">
            {Object.entries(arm.counts).map(([status, value]) => (
              <span key={status} className="num">
                {status} <span className="text-ink">{value}</span>
              </span>
            ))}
          </div>
        ) : null}
        {arm.unreached && arm.unreached.length > 0 ? (
          <div className="mt-2 border-t border-line/70 pt-1.5">
            <p className="label">Unreached boundaries ({arm.unreached.length})</p>
            <ul className="mt-1 flex flex-col gap-[2px]">
              {arm.unreached.map((entry) => (
                <li key={entry.point_id} className="flex items-center justify-between gap-2 font-mono text-[10.5px]">
                  <span className="truncate text-ink-soft">{entry.point_id}</span>
                  <span className="text-warn">{entry.status}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {arm.timing?.overhead_ratio !== undefined ? (
          <p className="mt-2 border-t border-line/70 pt-1.5 text-[10.5px] text-ink-faint">
            overhead {arm.timing.overhead_ratio.toFixed(2)}× · total {seconds(arm.timing.total_s, 2)}
          </p>
        ) : null}
        {runId ? (
          <a
            href={`#/run?run=${runId}`}
            className="mt-2 block truncate font-mono text-[10px] text-accent hover:underline"
          >
            {runId}
          </a>
        ) : null}
      </div>
    </div>
  )
}

function AgentTelemetry({
  agent,
  candidate,
  served,
}: {
  agent: AgentFile | null
  candidate: RepairCandidate
  served?: Record<string, { messages: number; input_tokens: number; output_tokens: number }>
}) {
  const model = agent?.model_reported ?? candidate.agent.model_reported
  const input = agent?.input_tokens ?? candidate.agent.input_tokens
  const output = agent?.output_tokens ?? candidate.agent.output_tokens
  const cost = agent?.cost_usd ?? candidate.cost_usd
  const wall = agent?.wall_s ?? candidate.agent.wall_s
  return (
    <div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Model alias" value={<span className="font-mono text-[13px]">{model}</span>} />
        <Stat label="Input tokens" value={tokens(input)} />
        <Stat label="Output tokens" value={tokens(output)} />
        <Stat label="Cost" value={usd(cost)} />
      </div>
      <div className="mt-3">
        <InfoRow label="Wall time" mono>
          {seconds(wall, 2)}
          {agent?.duration_api_ms !== undefined ? ` · api ${milliseconds(agent.duration_api_ms)}` : ''}
        </InfoRow>
        <InfoRow label="Turns" mono>
          {agent?.turns ?? candidate.agent.turns}
        </InfoRow>
        <InfoRow label="Agent" mono>
          {agent?.agent ?? '—'}
          {agent?.mode ? ` · mode ${agent.mode}` : ''}
        </InfoRow>
        <InfoRow label="Gateway" mono>
          {agent?.gateway ?? '—'}
          {agent?.nexus_cli ? ` · nexus ${agent.nexus_cli}` : ''}
        </InfoRow>
        <InfoRow label="Requested" mono>
          {agent?.requested_model ?? '—'}
        </InfoRow>
        <InfoRow label="Stop reason" mono>
          {agent?.stop_reason ?? '—'}
          {agent?.is_error ? ' · error' : ''}
        </InfoRow>
        {agent?.cache_read_tokens !== undefined ? (
          <InfoRow label="Cache read" mono>
            {tokens(agent.cache_read_tokens)}
          </InfoRow>
        ) : null}
        {served && Object.keys(served).length > 0 ? (
          <InfoRow label="Served models">
            <span className="font-mono text-[11px]">
              {Object.entries(served)
                .sort((a, b) => b[1].messages - a[1].messages)
                .map(([name, row]) => `${name} ×${row.messages}`)
                .join(' · ')}
            </span>
          </InfoRow>
        ) : null}
        {agent?.routing_note ? (
          <p className="mt-2 text-[10.5px] leading-relaxed text-ink-faint">{agent.routing_note}</p>
        ) : null}
      </div>
    </div>
  )
}

export function Repair({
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
  const iterations = useMemo(() => {
    const found = new Set<number>()
    for (const artifact of detail?.artifacts ?? []) {
      const match = /^repair\/iteration-(\d+)\//.exec(artifact)
      if (match) found.add(Number(match[1]))
    }
    return [...found].sort((left, right) => left - right)
  }, [detail])

  const [selected, setSelected] = useState<number | null>(null)
  const [tab, setTab] = useState<Tab>('patch')

  useEffect(() => {
    const requested = Number(hashParam('it'))
    const preferred =
      iterations.includes(requested) && Number.isFinite(requested)
        ? requested
        : iterations.length > 0
          ? iterations[iterations.length - 1]
          : null
    setSelected(preferred)
    setTab('patch')
  }, [iterations, runId])

  const base = selected !== null ? `repair/iteration-${selected}` : null
  const patch = useFile(runId, base ? `${base}/store.patch` : null)
  const prompt = useFile(runId, base ? `${base}/prompt.md` : null)
  const source = useFile(runId, base ? `${base}/store.py` : null)
  const agent = useFile(runId, base ? `${base}/agent.json` : null)
  const verification = useFile(runId, base ? `${base}/verification.json` : null)

  if (!runId) return <Empty title="No run selected">Choose a run to open its repair workspace.</Empty>
  if (error) {
    return (
      <div className="flex flex-col gap-3">
        <PageHeader eyebrow="Repair workspace" title={runId} />
        <ErrorBox>{error}</ErrorBox>
      </div>
    )
  }
  if (loading && !detail) return <Loading label="Loading repair artifacts" />
  if (!detail) return <Empty title="No report">This run has no report.json.</Empty>

  const repair = detail.repair
  const candidate = repair?.candidates.find((entry) => entry.iteration === selected) ?? null
  const agentFile = agent.data ? (JSON.parse(agent.data.text) as AgentFile) : null
  // The API recomputes the served-model split from the recorded event stream, so
  // iterations captured before the field existed still show which model ran.
  const served =
    (agent.data?.derived?.models_observed as Record<
      string,
      { messages: number; input_tokens: number; output_tokens: number }
    >) ?? agentFile?.models_observed
  const verificationFile = verification.data ? (JSON.parse(verification.data.text) as VerificationFile) : null

  if (!repair) {
    return (
      <div className="flex flex-col gap-5">
        <PageHeader
          eyebrow="Repair workspace"
          title={`${detail.report.target.name} · ${detail.report.scenario?.name ?? '—'}`}
          description={<span className="font-mono text-[11.5px] text-ink-faint">{detail.run_id}</span>}
        />
        <Panel title="No repair recorded">
          <Empty title="This run has no repair directory">
            A repair is produced by <span className="font-mono">powercut repair &lt;run_id&gt;</span> (or{' '}
            <span className="font-mono">POST /api/repair</span>), which writes{' '}
            <span className="font-mono">repair/iteration-N/</span> plus{' '}
            <span className="font-mono">repair/summary.json</span> next to the report. Nothing has been recorded for
            this run, so there are no candidate diffs, prompts or telemetry to show.
          </Empty>
        </Panel>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        eyebrow="Repair workspace"
        title={`${detail.report.target.name} · ${detail.report.scenario?.name ?? '—'}`}
        description={
          <>
            {repair.iterations} Nexus iteration{repair.iterations === 1 ? '' : 's'} against the recorded
            counterexample. Each candidate is re-verified independently on the public scenario and on a held-out
            scenario it never saw.
          </>
        }
        actions={
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12px] font-medium ${
              repair.verified
                ? 'border-pass/35 bg-pass-soft text-pass'
                : 'border-fail/35 bg-fail-soft text-fail'
            }`}
          >
            {repair.verified ? 'repair verified' : 'no verified repair'}
          </span>
        }
      />

      <Panel>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          <Stat label="Verified" value={repair.verified ? 'yes' : 'no'} tone={repair.verified ? 'pass' : 'fail'} />
          <Stat label="Iterations" value={num(repair.iterations)} />
          <Stat label="Spent" value={usd(repair.spent_usd)} hint="agent cost, as reported" />
          <Stat label="Model alias" value={<span className="font-mono text-[13px]">{repair.model_reported}</span>} />
          <Stat label="Repair duration" value={seconds(repair.duration_s, 1)} />
          <Stat
            label="Rejected candidates"
            value={num(repair.candidates.filter((entry) => !entry.verified).length)}
            tone={repair.candidates.some((entry) => !entry.verified) ? 'warn' : 'default'}
            hint={`${repair.candidates.length} recorded`}
          />
        </div>
      </Panel>

      <div className="grid items-start gap-5 lg:grid-cols-[260px_1fr]">
        <Panel title="Iterations" bodyClassName="!px-0 !py-0" hint={`${iterations.length} recorded`}>
          <ul>
            {iterations.map((iteration) => {
              const entry = repair.candidates.find((item) => item.iteration === iteration)
              const active = iteration === selected
              return (
                <li key={iteration}>
                  <button
                    type="button"
                    onClick={() => setSelected(iteration)}
                    aria-pressed={active}
                    className={`flex w-full items-center justify-between gap-2 border-b border-line/60 px-3 py-2 text-left text-[12px] transition-colors last:border-b-0 ${
                      active ? 'bg-raised' : 'hover:bg-raised/50'
                    }`}
                  >
                    <span className="flex flex-col gap-[2px]">
                      <span className={active ? 'font-medium text-ink' : 'text-ink-soft'}>
                        iteration {iteration}
                      </span>
                      {entry ? (
                        <span className="font-mono text-[10px] text-ink-faint">
                          public {entry.public.status} · held-out {entry.heldout?.status ?? '—'}
                        </span>
                      ) : null}
                    </span>
                    {entry ? <StatusPill status={entry.verified ? 'pass' : 'fail'} /> : null}
                  </button>
                </li>
              )
            })}
            {iterations.length === 0 ? (
              <li className="px-3 py-4 text-[11.5px] text-ink-faint">no iteration directories recorded</li>
            ) : null}
          </ul>
        </Panel>

        <div className="flex min-w-0 flex-col gap-5">
          {candidate ? (
            <Panel
              title={`Iteration ${candidate.iteration}`}
              hint={`candidate sha ${shortSha(candidate.source_sha256)}`}
              actions={<StatusPill status={candidate.verified ? 'pass' : 'fail'} />}
            >
              {candidate.verified ? (
                <div className="mb-3 rounded border border-pass/30 bg-pass-soft px-2.5 py-2 text-[11.5px] leading-relaxed text-pass">
                  Independent verification accepted this candidate: the public scenario and the held-out scenario both
                  pass with no lost records.
                </div>
              ) : (
                <div className="mb-3 rounded border border-fail/30 bg-fail-soft px-2.5 py-2 text-[11.5px] leading-relaxed text-fail">
                  <span className="font-semibold">Verification rejected this candidate.</span> Public{' '}
                  <span className="font-mono">{candidate.public.status}</span>, held-out{' '}
                  <span className="font-mono">{candidate.heldout?.status ?? 'not run'}</span>. The candidate was never
                  accepted as a repair, whatever the agent claimed.
                </div>
              )}

              <div className="grid gap-3 sm:grid-cols-2">
                <VerificationCard label="Public verification" arm={verificationFile?.public ?? null} runId={candidate.public.run_id} />
                <VerificationCard label="Held-out verification" arm={verificationFile?.heldout ?? null} runId={candidate.heldout?.run_id ?? null} />
              </div>

              <div className="mt-4 border-t border-line pt-3">
                <p className="label mb-2">Agent telemetry (as recorded)</p>
                <AgentTelemetry agent={agentFile} candidate={candidate} served={served} />
              </div>
            </Panel>
          ) : (
            <Panel title="Iteration">
              <Empty title="No candidate for this iteration">Select an iteration from the list.</Empty>
            </Panel>
          )}

          <Panel
            title="Repair artifact"
            actions={
              <div className="flex rounded-md border border-line bg-surface p-0.5">
                {(['patch', 'prompt', 'source'] as Tab[]).map((name) => (
                  <button
                    key={name}
                    type="button"
                    onClick={() => setTab(name)}
                    aria-pressed={tab === name}
                    className={`rounded px-2 py-[3px] text-[11px] capitalize transition-colors ${
                      tab === name ? 'bg-raised font-medium text-ink' : 'text-ink-soft hover:text-ink'
                    }`}
                  >
                    {name === 'patch' ? 'diff' : name}
                  </button>
                ))}
              </div>
            }
          >
            {tab === 'patch' ? (
              <div className="flex flex-col gap-2">
                <DiffView patch={patch.data?.text} emptyLabel={patch.loading ? 'loading patch…' : 'no patch recorded'} />
                {patch.error ? <p className="text-[11px] text-ink-faint">patch unavailable: {patch.error}</p> : null}
              </div>
            ) : null}
            {tab === 'prompt' ? (
              <div className="flex flex-col gap-2">
                <div className="flex items-center justify-between">
                  <span className="label">counterexample prompt sent to the agent</span>
                  {prompt.data ? <CopyButton value={prompt.data.text} /> : null}
                </div>
                <CodeBlock
                  code={prompt.data?.text}
                  caption={`repair/iteration-${selected}/prompt.md`}
                  maxHeight="34rem"
                  emptyLabel={prompt.loading ? 'loading prompt…' : 'no prompt recorded'}
                />
              </div>
            ) : null}
            {tab === 'source' ? (
              <CodeBlock
                code={source.data?.text}
                caption={`repair/iteration-${selected}/store.py`}
                maxHeight="34rem"
                emptyLabel={source.loading ? 'loading candidate source…' : 'no candidate source recorded'}
              />
            ) : null}
          </Panel>

          <div className="flex flex-wrap items-center gap-2 text-[11px] text-ink-faint">
            <span className="label">artifacts</span>
            {detail.artifacts
              .filter((artifact) => artifact.startsWith(`repair/iteration-${selected}/`))
              .map((artifact) => (
                <Tag key={artifact}>{artifact.split('/').pop()}</Tag>
              ))}
          </div>
        </div>
      </div>
    </div>
  )
}
