import { useCallback, useMemo } from 'react'
import { api, useApi } from './lib/api'
import { useRoute } from './lib/route'
import { useTheme } from './lib/theme'
import type { Health, RunDetail as RunDetailData, RunRow, TargetEntry } from './lib/types'
import { Layout } from './components/Layout'
import { Story } from './views/Story'
import { Overview } from './views/Overview'
import { RunDetail } from './views/RunDetail'
import { Timeline } from './views/Timeline'
import { Matrix } from './views/Matrix'
import { Repair } from './views/Repair'
import { Compare } from './views/Compare'
import { Benchmark } from './views/Benchmark'
import { Empty, ErrorBoundary } from './components/ui'

export default function App() {
  const route = useRoute()
  const { theme, toggle } = useTheme()

  const health = useApi<Health>('/health', () => api.health())
  const targets = useApi<{ targets: TargetEntry[] }>('/targets', () => api.targets())
  const runs = useApi<{ runs: RunRow[] }>('/runs?limit=200', () => api.runs(200))

  const runRows = useMemo(() => runs.data?.runs ?? [], [runs.data])
  // The landing view is a narrative, so it opens on a run that tells one: the newest
  // failing campaign with a repair, else the newest failing one, else whatever exists.
  const landing = useMemo(() => {
    const repaired = runRows.find((row) => row.has_repair && row.status === 'fail')
    return (repaired ?? runRows.find((row) => row.status === 'fail') ?? runRows[0])?.run_id ?? null
  }, [runRows])
  const selectedRunId =
    route.runId ?? (route.view === 'story' ? landing : runRows[0]?.run_id) ?? null

  const detail = useApi<RunDetailData>(
    selectedRunId ? `/runs/${selectedRunId}` : null,
    () => api.run(selectedRunId as string),
  )

  const refresh = useCallback(() => {
    runs.reload()
    health.reload()
  }, [runs, health])

  const view = () => {
    switch (route.view) {
      case 'story':
        return (
          <Story
            detail={detail.data}
            runId={selectedRunId}
            runs={runRows}
            loading={detail.loading}
            error={detail.error}
          />
        )
      case 'overview':
        return (
          <Overview
            runs={runRows}
            targets={targets.data?.targets ?? []}
            health={health.data}
            onRefresh={refresh}
            loading={runs.loading}
          />
        )
      case 'run':
        return (
          <RunDetail
            detail={detail.data}
            runId={selectedRunId}
            loading={detail.loading}
            error={detail.error}
          />
        )
      case 'timeline':
        return (
          <Timeline detail={detail.data} runId={selectedRunId} loading={detail.loading} error={detail.error} />
        )
      case 'matrix':
        return <Matrix detail={detail.data} runId={selectedRunId} loading={detail.loading} error={detail.error} />
      case 'repair':
        return <Repair detail={detail.data} runId={selectedRunId} loading={detail.loading} error={detail.error} />
      case 'compare':
        return <Compare detail={detail.data} runId={selectedRunId} loading={detail.loading} error={detail.error} />
      case 'benchmark':
        return <Benchmark />
      default:
        return <Empty title="Unknown view">Pick a section in the sidebar.</Empty>
    }
  }

  return (
    <Layout
      route={route}
      runs={runRows}
      activeRunId={selectedRunId}
      health={health.data}
      theme={theme}
      onToggleTheme={toggle}
    >
      {runs.error ? (
        <div className="mb-4 rounded-md border border-fail/35 bg-fail-soft px-3 py-2 text-[12px] text-fail">
          Cannot reach the Powercut API ({runs.error}). Start it with{' '}
          <span className="font-mono">.venv/bin/python -m powercut serve --port 8001</span>.
        </div>
      ) : null}
      <ErrorBoundary key={`${route.view}:${selectedRunId ?? ''}`}>{view()}</ErrorBoundary>
    </Layout>
  )
}
