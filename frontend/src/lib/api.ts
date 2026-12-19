import { useCallback, useEffect, useRef, useState } from 'react'
import type {
  BenchmarkDetail,
  BenchmarkListRow,
  Health,
  JobState,
  RunDetail,
  RunRow,
  ScanEvent,
  TargetEntry,
} from './types'

const BASE = '/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(BASE + path, {
    headers: { Accept: 'application/json', ...(init?.body ? { 'Content-Type': 'application/json' } : {}) },
    ...init,
  })
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`
    try {
      const payload = (await response.json()) as { detail?: string }
      if (payload?.detail) detail = payload.detail
    } catch {
      /* body was not JSON */
    }
    throw new Error(detail)
  }
  return (await response.json()) as T
}

export const api = {
  health: () => request<Health>('/health'),
  targets: () => request<{ targets: TargetEntry[] }>('/targets'),
  runs: (limit = 30) => request<{ runs: RunRow[] }>(`/runs?limit=${limit}`),
  run: (runId: string) => request<RunDetail>(`/runs/${encodeURIComponent(runId)}`),
  file: (runId: string, path: string) =>
    request<{ path: string; text: string }>(
      `/runs/${encodeURIComponent(runId)}/file?path=${encodeURIComponent(path)}`,
    ),
  benchmarks: () => request<{ benchmarks: BenchmarkListRow[] }>('/benchmarks'),
  benchmark: (runId: string) => request<BenchmarkDetail>(`/benchmarks/${encodeURIComponent(runId)}`),
  scan: (body: { target: string; scenario: string }) =>
    request<{ job_id: string; target: string }>('/scan', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  job: (jobId: string) => request<JobState>(`/jobs/${encodeURIComponent(jobId)}`),
}

/** One-shot GET with loading/error state and a manual reload trigger. */
export function useApi<T>(path: string | null, fetcher?: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState<boolean>(path !== null || Boolean(fetcher))
  const [nonce, setNonce] = useState(0)
  const alive = useRef(true)
  const lastPath = useRef(path)

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  useEffect(() => {
    if (path === null && !fetcher) {
      setLoading(false)
      return
    }
    // Switching to a different resource must not show the previous resource's data
    // while the new request is in flight; a manual reload keeps it to avoid a flash.
    if (lastPath.current !== path) {
      lastPath.current = path
      setData(null)
    }
    let cancelled = false
    setLoading(true)
    setError(null)
    const run = async () => {
      try {
        const result = await (fetcher ? fetcher() : request<T>(path as string))
        if (!cancelled) {
          setData(result)
          setError(null)
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : String(err))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void run()
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, nonce])

  const reload = useCallback(() => setNonce((n) => n + 1), [])
  return { data, error, loading, reload }
}

/**
 * Subscribe to a scan/repair job's Server-Sent Events stream.
 * The server replays its backlog before streaming live events, so identical
 * frames can arrive twice; `key` lets callers de-duplicate.
 */
export function subscribe(jobId: string, onEvent: (event: ScanEvent) => void): () => void {
  const source = new EventSource(`${BASE}/events/${encodeURIComponent(jobId)}`)
  source.onmessage = (message) => {
    try {
      const parsed = JSON.parse(message.data) as ScanEvent
      onEvent(parsed)
      if (parsed.event === 'closed') source.close()
    } catch {
      /* keep-alive comments never reach here */
    }
  }
  source.onerror = () => source.close()
  return () => source.close()
}

/** Read one artifact file of a run (e.g. `target/store.py`, `repair/iteration-1/store.patch`). */
export function useFile(runId: string | null, path: string | null) {
  return useApi<{ path: string; text: string; derived?: Record<string, unknown> }>(
    runId && path ? `file:${runId}:${path}` : null,
    () => api.file(runId as string, path as string),
  )
}
