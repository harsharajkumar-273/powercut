import { Component, useState, type ReactNode } from 'react'
import { IconCopy } from './Icons'

export function Panel({
  title,
  hint,
  actions,
  children,
  className = '',
  bodyClassName = '',
  dense = false,
}: {
  title?: string
  hint?: string
  actions?: ReactNode
  children: ReactNode
  className?: string
  bodyClassName?: string
  dense?: boolean
}) {
  return (
    <section
      className={`rounded-lg border border-line bg-surface shadow-[0_1px_0_rgba(0,0,0,0.02)] ${className}`}
    >
      {title ? (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
          <div className="flex min-w-0 items-baseline gap-2">
            <h2 className="text-[12.5px] font-semibold tracking-[-0.01em] text-ink">{title}</h2>
            {hint ? <span className="truncate text-[11.5px] text-ink-faint">{hint}</span> : null}
          </div>
          {actions ? <div className="flex items-center gap-1.5">{actions}</div> : null}
        </header>
      ) : null}
      <div className={`${dense ? 'px-4 py-2' : 'px-4 py-3.5'} ${bodyClassName}`}>{children}</div>
    </section>
  )
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow: string
  title: string
  description?: ReactNode
  actions?: ReactNode
}) {
  return (
    <header className="mb-5 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <p className="label mb-1.5">{eyebrow}</p>
        <h1 className="text-[19px] font-semibold tracking-[-0.02em] text-ink">{title}</h1>
        {description ? (
          <div className="mt-1.5 max-w-3xl text-[12.5px] leading-relaxed text-ink-soft">{description}</div>
        ) : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  )
}

export function Stat({
  label,
  value,
  unit,
  tone = 'default',
  hint,
}: {
  label: string
  value: ReactNode
  unit?: string
  tone?: 'default' | 'fail' | 'pass' | 'warn' | 'muted'
  hint?: string
}) {
  const color =
    tone === 'fail'
      ? 'text-fail'
      : tone === 'pass'
        ? 'text-pass'
        : tone === 'warn'
          ? 'text-warn'
          : tone === 'muted'
            ? 'text-ink-faint'
            : 'text-ink'
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="label truncate">{label}</span>
      <span className="flex items-baseline gap-1">
        <span className={`num text-[17px] font-semibold leading-none tracking-[-0.01em] ${color}`}>
          {value}
        </span>
        {unit ? <span className="num text-[11px] text-ink-faint">{unit}</span> : null}
      </span>
      {hint ? <span className="text-[11px] leading-tight text-ink-faint">{hint}</span> : null}
    </div>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-line-strong px-6 py-10 text-center">
      <p className="text-[13px] font-medium text-ink">{title}</p>
      {children ? <div className="max-w-xl text-[12px] leading-relaxed text-ink-soft">{children}</div> : null}
    </div>
  )
}

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-6 text-[12px] text-ink-faint">
      <span className="h-[6px] w-[6px] animate-pulse rounded-full bg-accent" />
      <span>{label}…</span>
    </div>
  )
}

export function ErrorBox({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-md border border-fail/35 bg-fail-soft px-3 py-2 text-[12px] leading-relaxed text-fail">
      {children}
    </div>
  )
}

/** Catches a render error in one view so the shell and navigation stay usable. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state: { error: Error | null } = { error: null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  render() {
    if (this.state.error) {
      return (
        <div className="flex flex-col gap-3">
          <Empty title="This view failed to render">
            <span className="font-mono text-[11.5px]">{this.state.error.message}</span>
          </Empty>
          <div>
            <button
              type="button"
              onClick={() => this.setState({ error: null })}
              className="rounded-md border border-line bg-surface px-2.5 py-1 text-[11.5px] text-ink-soft transition-colors hover:border-line-strong hover:text-ink"
            >
              Try again
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

export function CopyButton({ value, label = 'Copy' }: { value: string; label?: string }) {
  const [done, setDone] = useState(false)
  return (
    <button
      type="button"
      className="inline-flex items-center gap-1.5 rounded-md border border-line bg-surface px-2 py-1 text-[11px] text-ink-soft transition-colors hover:border-line-strong hover:text-ink"
      onClick={() => {
        void navigator.clipboard?.writeText(value).then(() => {
          setDone(true)
          window.setTimeout(() => setDone(false), 1400)
        })
      }}
    >
      <IconCopy />
      {done ? 'Copied' : label}
    </button>
  )
}

export function Tag({ children, title }: { children: ReactNode; title?: string }) {
  return (
    <span
      title={title}
      className="inline-flex items-center rounded border border-line bg-raised px-1.5 py-[1px] font-mono text-[11px] text-ink-soft"
    >
      {children}
    </span>
  )
}

/** A narrow horizontal meter: value relative to `max`, always from real data. */
export function Meter({
  value,
  max,
  tone = 'accent',
  label,
}: {
  value: number
  max: number
  tone?: 'accent' | 'pass' | 'fail' | 'warn' | 'neutral'
  label?: string
}) {
  const pct = max > 0 ? Math.max(2, Math.min(100, (value / max) * 100)) : 0
  const color =
    tone === 'pass'
      ? 'bg-pass'
      : tone === 'fail'
        ? 'bg-fail'
        : tone === 'warn'
          ? 'bg-warn'
          : tone === 'neutral'
            ? 'bg-ink-faint'
            : 'bg-accent'
  return (
    <div className="flex items-center gap-2">
      <div className="h-[5px] w-full max-w-[180px] overflow-hidden rounded-full bg-raised">
        <div className={`h-full rounded-full ${color} transition-[width] duration-300`} style={{ width: `${pct}%` }} />
      </div>
      {label ? <span className="num shrink-0 text-[11px] text-ink-soft">{label}</span> : null}
    </div>
  )
}

/** Ordered key/value table for the small `{"ORD-101": "paid"}` snapshots. */
export function RecordTable({
  record,
  caption,
  tone = 'neutral',
}: {
  record?: Record<string, string> | null
  caption?: string
  tone?: 'neutral' | 'pass' | 'fail' | 'warn'
}) {
  const rows = record ? Object.entries(record) : []
  const border =
    tone === 'fail'
      ? 'border-fail/30'
      : tone === 'pass'
        ? 'border-pass/30'
        : tone === 'warn'
          ? 'border-warn/30'
          : 'border-line'
  return (
    <div className="min-w-0">
      {caption ? <p className="label mb-1">{caption}</p> : null}
      {rows.length === 0 ? (
        <div className={`rounded-md border border-dashed ${border} px-2 py-1.5 font-mono text-[11px] text-ink-faint`}>
          {record === null ? 'null (unreadable)' : '{} — empty'}
        </div>
      ) : (
        <table className={`w-full border-collapse overflow-hidden rounded-md border ${border} text-[11.5px]`}>
          <tbody>
            {rows.map(([key, value]) => (
              <tr key={key} className="border-b border-line/60 last:border-b-0">
                <td className="w-[45%] bg-raised/60 px-2 py-1 font-mono text-ink-soft">{key}</td>
                <td className="px-2 py-1 font-mono text-ink">{value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
