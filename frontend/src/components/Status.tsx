import type { ReactNode } from 'react'

type Tone = 'pass' | 'fail' | 'warn' | 'accent' | 'neutral'

const TONE: Record<Tone, { chip: string; dot: string }> = {
  pass: { chip: 'border-pass/35 bg-pass-soft text-pass', dot: 'bg-pass' },
  fail: { chip: 'border-fail/35 bg-fail-soft text-fail', dot: 'bg-fail' },
  warn: { chip: 'border-warn/35 bg-warn-soft text-warn', dot: 'bg-warn' },
  accent: { chip: 'border-accent/35 bg-accent-soft text-accent', dot: 'bg-accent' },
  neutral: { chip: 'border-line-strong bg-raised text-ink-soft', dot: 'bg-ink-faint' },
}

export function toneFor(status?: string | null): Tone {
  switch (status) {
    case 'pass':
      return 'pass'
    case 'fail':
      return 'fail'
    case 'unsupported':
    case 'inconclusive':
      return 'warn'
    case 'running':
      return 'accent'
    default:
      return 'neutral'
  }
}

export function StatusPill({
  status,
  size = 'sm',
  pulse = false,
}: {
  status?: string | null
  size?: 'sm' | 'md'
  pulse?: boolean
}) {
  const tone = toneFor(status)
  const label = status ?? 'unknown'
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-medium ${
        size === 'md' ? 'px-2.5 py-1 text-[12px]' : 'px-2 py-[2px] text-[11px]'
      } ${TONE[tone].chip}`}
    >
      <span className={`h-[5px] w-[5px] rounded-full ${TONE[tone].dot} ${pulse ? 'animate-pulse' : ''}`} />
      <span className="lowercase tracking-[0.01em]">{label}</span>
    </span>
  )
}

export function StatusDot({ status }: { status?: string | null }) {
  const tone = toneFor(status)
  return <span className={`inline-block h-[6px] w-[6px] rounded-full ${TONE[tone].dot}`} />
}

export function LegendItem({
  status,
  label,
  count,
  onClick,
  active,
}: {
  status: string
  label?: string
  count?: number
  onClick?: () => void
  active?: boolean
}) {
  const tone = toneFor(status)
  const Body = (
    <>
      <span className={`h-[9px] w-[9px] rounded-[2px] ${TONE[tone].dot}`} />
      <span className="text-[11.5px] text-ink-soft">{label ?? status}</span>
      <span className="num text-[11.5px] text-ink">{count ?? '—'}</span>
    </>
  )
  if (!onClick) {
    return <span className="inline-flex items-center gap-1.5">{Body}</span>
  }
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`inline-flex items-center gap-1.5 rounded px-1.5 py-0.5 transition-colors hover:bg-raised ${
        active ? 'bg-raised' : ''
      }`}
    >
      {Body}
    </button>
  )
}

export function Verdict({
  status,
  detail,
  children,
}: {
  status?: string | null
  detail?: string | null
  children?: ReactNode
}) {
  const tone = toneFor(status)
  const accent =
    tone === 'fail'
      ? 'text-fail'
      : tone === 'pass'
        ? 'text-pass'
        : tone === 'warn'
          ? 'text-warn'
          : 'text-ink'
  return (
    <div className="min-w-0">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className={`text-[26px] font-semibold leading-none tracking-[-0.02em] lowercase ${accent}`}>
          {status ?? 'unknown'}
        </span>
        {children}
      </div>
      {detail ? <p className="mt-2 max-w-3xl text-[12px] leading-relaxed text-ink-soft">{detail}</p> : null}
    </div>
  )
}
