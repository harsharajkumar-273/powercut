import { useEffect, useState } from 'react'

export const VIEWS = [
  'story',
  'overview',
  'run',
  'timeline',
  'matrix',
  'repair',
  'compare',
  'benchmark',
] as const

export type ViewId = (typeof VIEWS)[number]

export const VIEW_LABELS: Record<ViewId, string> = {
  story: 'The story',
  overview: 'Overview',
  run: 'Run detail',
  timeline: 'Timeline',
  matrix: 'Crash matrix',
  repair: 'Repair workspace',
  compare: 'Before / after',
  benchmark: 'Benchmark',
}

export const VIEW_HINTS: Record<ViewId, string> = {
  story: 'Pass → crash → loss → repair → verified',
  overview: 'All recorded campaigns',
  run: 'Verdict, checks, timing',
  timeline: 'Persistence operations in order',
  matrix: 'One cell per tested boundary',
  repair: 'Iterations, diffs, verification',
  compare: 'Original against verified repair',
  benchmark: 'Baseline vs Powercut',
}

export interface Route {
  view: ViewId
  runId: string | null
}

function isView(value: string): value is ViewId {
  return (VIEWS as readonly string[]).includes(value)
}

export function parseRoute(hash: string): Route {
  const clean = hash.replace(/^#\/?/, '')
  const [path, query = ''] = clean.split('?')
  const view = isView(path) && path ? path : 'story'
  const params = new URLSearchParams(query)
  return { view, runId: params.get('run') }
}

export function href(view: ViewId, runId?: string | null): string {
  return runId ? `#/${view}?run=${encodeURIComponent(runId)}` : `#/${view}`
}

export function navigate(view: ViewId, runId?: string | null): void {
  window.location.hash = href(view, runId)
}

/** Read a secondary query parameter from the current hash, e.g. `it` in #/repair?run=…&it=2 */
export function hashParam(name: string): string | null {
  const query = window.location.hash.split('?')[1] ?? ''
  return new URLSearchParams(query).get(name)
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.hash))
  useEffect(() => {
    const onChange = () => setRoute(parseRoute(window.location.hash))
    window.addEventListener('hashchange', onChange)
    onChange()
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}
