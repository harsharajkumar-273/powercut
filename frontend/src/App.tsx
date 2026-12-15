import { useCallback, useMemo } from 'react'
import { api, useApi } from './lib/api'
import { useRoute } from './lib/route'
import { useTheme } from './lib/theme'
import type { Health, RunDetail as RunDetailData, RunRow, TargetEntry } from './lib/types'
import { Layout } from './components/Layout'
import { Overview } from './views/Overview'
import { RunDetail } from './views/RunDetail'
import { Timeline } from './views/Timeline'
import { Matrix } from './views/Matrix'
import { Repair } from './views/Repair'
import { Compare } from './views/Compare'
import { Benchmark } from './views/Benchmark'
import { Empty } from './components/ui'

export default function App() {
  const route = useRoute()
  const { theme, toggle } = useTheme()

  const health = useApi<Health>('/health', () => api.health())
  const targets = useApi<{ targets: TargetEntry[] }>('/targets', () => api.targets())
  const runs = useApi<{ runs: RunRow[] }>('/runs?limit=40', () => api.runs(40))

  const runRows = useMemo(() => runs.data?.runs ?? [], [runs.data])
  const selectedRunId = route.runId ?? runRows[0]?.run_id ?? null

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
      {view()}
    </Layout>
  )
}
