import { useEffect, useState } from 'react'
import type { RunDetail } from '../lib/types'
import { useFile } from '../lib/api'
import { viewReport } from '../lib/report'
import { num, shortSha } from '../lib/format'
import { CodeBlock, DiffView } from '../components/Code'
import { Empty, ErrorBox, Loading, PageHeader, Panel, Stat } from '../components/ui'
import { StatusPill } from '../components/Status'

export function Compare({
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
  const view = detail ? viewReport(detail.report) : null
  const verified = detail?.repair?.candidates.filter((candidate) => candidate.verified) ?? []
  const candidate = verified.length > 0 ? verified[verified.length - 1] : null
  const iteration = candidate?.iteration ?? null
  const [showDiff, setShowDiff] = useState(true)

  const original = useFile(runId, 'target/store.py')
  const repaired = useFile(runId, iteration !== null ? `repair/iteration-${iteration}/store.py` : null)
  const patch = useFile(runId, iteration !== null ? `repair/iteration-${iteration}/store.patch` : null)

  useEffect(() => {
    setShowDiff(true)
  }, [runId, iteration])

  if (!runId) return <Empty title="No run selected">Choose a run with a verified repair.</Empty>
  if (error) {
    return (
      <div className="flex flex-col gap-3">
        <PageHeader eyebrow="Before / after" title={runId} />
        <ErrorBox>{error}</ErrorBox>
      </div>
    )
  }
  if (loading && !detail) return <Loading label="Loading sources" />
  if (!detail) return <Empty title="No report">This run has no report.json.</Empty>

  if (!candidate) {
    const rejected = detail.repair?.candidates.length ?? 0
    return (
      <div className="flex flex-col gap-5">
        <PageHeader
          eyebrow="Before / after"
          title={`${detail.report.target.name} · ${view?.scenario.name ?? '—'}`}
          description={<span className="font-mono text-[11.5px] text-ink-faint">{detail.run_id}</span>}
        />
        <Panel title="No verified repair">
          <Empty title="Nothing to compare">
            {rejected > 0
              ? `This run recorded ${rejected} repair iteration${rejected === 1 ? '' : 's'}, but independent verification rejected every candidate — so there is no repaired source to stand beside the original.`
              : 'This run has no repair artifacts at all, so there is no repaired source to compare against the original.'}
          </Empty>
        </Panel>
        <Panel title="Original source" hint="target/store.py">
          <CodeBlock
            code={original.data?.text}
            caption="target/store.py"
            highlight={(view?.points ?? []).filter((point) => point.status === 'fail').map((point) => point.line ?? 0)}
            maxHeight="30rem"
            emptyLabel={original.loading ? 'loading source…' : 'source not recorded for this run'}
          />
        </Panel>
      </div>
    )
  }

  const failingLines = (view?.points ?? [])
    .filter((point) => point.status === 'fail')
    .map((point) => point.line ?? 0)
    .filter((line) => line > 0)

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        eyebrow="Before / after"
        title={`${detail.report.target.name} · verified repair`}
        description={
          <>
            Original recorded source against the candidate that passed independent verification (iteration{' '}
            {iteration}). Verdicts come from the recorded reports, not from the diff.
          </>
        }
        actions={
          <button
            type="button"
            onClick={() => setShowDiff((value) => !value)}
            className="rounded-md border border-line bg-surface px-2.5 py-1 text-[11.5px] text-ink-soft hover:border-line-strong hover:text-ink"
          >
            {showDiff ? 'Hide diff' : 'Show diff'}
          </button>
        }
      />

      <div className="grid gap-4 md:grid-cols-2">
        <Panel
          title="Before · original"
          hint={`sha ${shortSha(detail.report.target.source_sha256)}`}
          actions={<StatusPill status={detail.report.status} size="md" />}
        >
          <div className="grid grid-cols-3 gap-3">
            <Stat label="Boundaries" value={num(view?.points.length ?? 0)} />
            <Stat
              label="Lost data"
              value={num(view?.counts.fail ?? 0)}
              tone={(view?.counts.fail ?? 0) > 0 ? 'fail' : 'default'}
            />
            <Stat label="Lines" value={num(detail.report.target.source_lines)} />
          </div>
          <p className="mt-2 text-[11px] leading-relaxed text-ink-faint">
            Failing boundaries are highlighted at their source lines.
          </p>
        </Panel>
        <Panel
          title={`After · iteration ${iteration}`}
          hint={`sha ${shortSha(candidate.source_sha256)}`}
          actions={<StatusPill status={candidate.public.status} size="md" />}
        >
          <div className="grid grid-cols-3 gap-3">
            <Stat label="Public run" value={<span className="font-mono text-[11px]">{candidate.public.status}</span>} tone="pass" />
            <Stat
              label="Held-out run"
              value={<span className="font-mono text-[11px]">{candidate.heldout?.status ?? '—'}</span>}
              tone={candidate.heldout?.status === 'pass' ? 'pass' : 'warn'}
            />
            <Stat label="Boundaries" value={num(candidate.public.counts.pass ?? 0)} hint="public passes" />
          </div>
          <p className="mt-2 text-[11px] leading-relaxed text-ink-faint">
            Verified by re-running the crash campaign on the public scenario and on a held-out scenario the agent
            never saw.
          </p>
        </Panel>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Panel title="Original source" hint="target/store.py">
          <CodeBlock
            code={original.data?.text}
            caption="target/store.py"
            highlight={failingLines}
            maxHeight="34rem"
            emptyLabel={original.loading ? 'loading source…' : 'no source recorded'}
          />
        </Panel>
        <Panel title="Repaired source" hint={`repair/iteration-${iteration}/store.py`}>
          <CodeBlock
            code={repaired.data?.text}
            caption={`repair/iteration-${iteration}/store.py`}
            maxHeight="34rem"
            emptyLabel={repaired.loading ? 'loading source…' : 'no repaired source recorded'}
          />
        </Panel>
      </div>

      {showDiff ? (
        <Panel title="Exact change" hint={`repair/iteration-${iteration}/store.patch`}>
          <DiffView patch={patch.data?.text} maxHeight="34rem" />
        </Panel>
      ) : null}
    </div>
  )
}
