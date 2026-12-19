import { href } from '../lib/route'
import type { Health, RunRow } from '../lib/types'
import { runStamp } from '../lib/format'
import { VIEW_HINTS, VIEW_LABELS, VIEWS, type Route, type ViewId } from '../lib/route'
import { IconCrash, IconMoon, IconSun } from './Icons'
import { StatusDot } from './Status'

function NavItem({
  view,
  route,
  runId,
  disabled,
}: {
  view: ViewId
  route: Route
  runId: string | null
  disabled?: boolean
}) {
  const active = route.view === view
  if (disabled) {
    return (
      <div
        title="Select a run first"
        className="flex cursor-not-allowed items-center justify-between rounded-md px-2.5 py-[7px] text-[12.5px] text-ink-faint/60"
      >
        <span>{VIEW_LABELS[view]}</span>
      </div>
    )
  }
  return (
    <a
      href={href(view, runId)}
      aria-current={active ? 'page' : undefined}
      className={`flex items-center justify-between gap-2 rounded-md px-2.5 py-[7px] text-[12.5px] transition-colors ${
        active
          ? 'bg-raised font-medium text-ink'
          : 'text-ink-soft hover:bg-raised/60 hover:text-ink'
      }`}
    >
      <span>{VIEW_LABELS[view]}</span>
      {active ? <span className="h-[5px] w-[5px] rounded-full bg-accent" /> : null}
    </a>
  )
}

export function Layout({
  route,
  runs,
  activeRunId,
  health,
  theme,
  onToggleTheme,
  children,
}: {
  route: Route
  runs: RunRow[]
  activeRunId?: string | null
  health: Health | null
  theme: 'light' | 'dark'
  onToggleTheme: () => void
  children: React.ReactNode
}) {
  const selected = activeRunId ?? route.runId ?? runs[0]?.run_id ?? null
  const runViews: ViewId[] = ['run', 'timeline', 'matrix', 'repair', 'compare']
  const runDisabled = runs.length === 0

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="sticky top-0 z-20 hidden h-screen w-[228px] shrink-0 flex-col border-r border-line bg-surface md:flex">
        <div className="flex items-center gap-2 px-4 py-4">
          <span className="flex h-[22px] w-[22px] items-center justify-center rounded-[5px] bg-ink text-canvas">
            <IconCrash />
          </span>
          <div className="leading-none">
            <div className="text-[12.5px] font-semibold tracking-[0.06em] text-ink">POWERCUT</div>
            <div className="mt-1 text-[11px] tracking-[0.02em] text-ink-faint">
              crash consistency, measured
            </div>
          </div>
        </div>

        <div className="border-y border-line px-3 py-2.5">
          <p className="label mb-1.5">Active run</p>
          <select
            aria-label="Select run"
            value={selected ?? ''}
            onChange={(event) => {
              const id = event.target.value
              window.location.hash = href(route.view, id)
            }}
            className="w-full rounded-md border border-line bg-canvas px-2 py-[6px] font-mono text-[11px] text-ink focus:border-accent focus:outline-none"
          >
            {runs.length === 0 ? <option value="">no runs recorded</option> : null}
            {runs.map((run) => (
              <option key={run.run_id} value={run.run_id} title={run.run_id}>
                {runStamp(run.run_id).slice(11)} · {run.target} · {run.status}
              </option>
            ))}
          </select>
          {selected ? (
            <p className="mt-2 break-all font-mono text-[11px] leading-relaxed text-ink-faint">{selected}</p>
          ) : null}
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-3">
          <p className="label px-2.5 pb-1.5">Narrative</p>
          <NavItem view="story" route={route} runId={selected} />
          <p className="label px-2.5 pb-1.5 pt-4">Records</p>
          <NavItem view="overview" route={route} runId={selected} />
          <NavItem view="benchmark" route={route} runId={selected} />
          <p className="label px-2.5 pb-1.5 pt-4">Evidence</p>
          {runViews.map((view) => (
            <NavItem key={view} view={view} route={route} runId={selected} disabled={runDisabled} />
          ))}
        </nav>

        <div className="border-t border-line px-3 py-2.5 text-[11px] text-ink-faint">
          <div className="flex items-center justify-between py-[3px]">
            <span className="flex items-center gap-1.5">
              <StatusDot status={health?.sandbox.docker.ok ? 'pass' : 'fail'} />
              Docker sandbox
            </span>
            <span className="font-mono">{health ? (health.sandbox.docker.ok ? 'ok' : 'down') : '—'}</span>
          </div>
          <div className="flex items-center justify-between py-[3px]">
            <span className="flex items-center gap-1.5">
              <StatusDot status={health?.nexus.ok ? 'pass' : 'fail'} />
              Nexus agent
            </span>
            <span className="font-mono">{health ? (health.nexus.ok ? 'ok' : 'down') : '—'}</span>
          </div>
          <div className="flex items-center justify-between py-[3px]">
            <span>Runs</span>
            <span className="num font-mono">{health?.runs ?? runs.length}</span>
          </div>
          <div className="flex items-center justify-between py-[3px]">
            <span>API version</span>
            <span className="font-mono">{health?.powercut ?? '—'}</span>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex items-center gap-3 border-b border-line bg-canvas/90 px-4 py-2.5 backdrop-blur md:px-6">
          <div className="flex items-center gap-2 md:hidden">
            <span className="flex h-[20px] w-[20px] items-center justify-center rounded-[4px] bg-ink text-canvas">
              <IconCrash />
            </span>
            <span className="text-[11.5px] font-semibold tracking-[0.06em]">POWERCUT</span>
          </div>
          <div className="hidden min-w-0 items-center gap-2 text-[12px] md:flex">
            <span className="text-ink-soft">{VIEW_LABELS[route.view]}</span>
            <span className="text-ink-faint">/</span>
            <span className="truncate font-mono text-[11px] text-ink-faint">
              {selected ?? 'no run selected'}
            </span>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <select
              aria-label="Select run"
              value={selected ?? ''}
              onChange={(event) => {
                window.location.hash = href(route.view, event.target.value)
              }}
              className="w-[186px] rounded-md border border-line bg-surface px-1.5 py-[4px] font-mono text-[11px] text-ink md:hidden"
            >
              {runs.length === 0 ? <option value="">no runs</option> : null}
              {runs.map((run) => (
                <option key={run.run_id} value={run.run_id}>
                  {runStamp(run.run_id).slice(11)} · {run.target}
                </option>
              ))}
            </select>
            <span className="hidden text-[11px] text-ink-faint lg:inline">{VIEW_HINTS[route.view]}</span>
            <button
              type="button"
              onClick={onToggleTheme}
              aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
              className="flex h-[26px] w-[26px] items-center justify-center rounded-md border border-line bg-surface text-ink-soft transition-colors hover:text-ink"
            >
              {theme === 'dark' ? <IconSun /> : <IconMoon />}
            </button>
          </div>
        </header>

        <nav className="flex gap-1 overflow-x-auto border-b border-line bg-surface px-2 py-1.5 md:hidden">
          {VIEWS.map((view) => {
            const active = route.view === view
            const disabled = runViews.includes(view) && runs.length === 0
            return (
              <a
                key={view}
                href={disabled ? '#/overview' : href(view, selected)}
                aria-disabled={disabled}
                className={`whitespace-nowrap rounded px-2.5 py-1 text-[11.5px] ${
                  active ? 'bg-raised font-medium text-ink' : 'text-ink-soft'
                } ${disabled ? 'pointer-events-none opacity-40' : ''}`}
              >
                {VIEW_LABELS[view]}
              </a>
            )
          })}
        </nav>

        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-5 md:px-6 md:py-6">{children}</main>
      </div>
    </div>
  )
}
