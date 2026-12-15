/** Display helpers. Every value here is derived from API data, never invented. */

export function shortSha(value?: string | null, length = 7): string {
  if (!value) return '—'
  return value.slice(0, length)
}

export function num(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return value.toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

export function seconds(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined) return '—'
  return `${num(value, digits)}s`
}

export function milliseconds(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  if (value < 1000) return `${num(value, 0)}ms`
  return `${num(value / 1000, 2)}s`
}

export function usd(value: number | null | undefined, digits = 4): string {
  if (value === null || value === undefined) return '—'
  return `$${num(value, digits)}`
}

export function tokens(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  if (value < 1000) return num(value)
  return `${num(value / 1000, 1)}k`
}

export function timestamp(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const iso = date.toISOString()
  return `${iso.slice(0, 10)} ${iso.slice(11, 19)}Z`
}

export function relative(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const diff = Date.now() - date.getTime()
  const minutes = Math.round(diff / 60000)
  if (Math.abs(minutes) < 1) return 'just now'
  if (Math.abs(minutes) < 60) return `${minutes}m ago`
  const hours = Math.round(minutes / 60)
  if (Math.abs(hours) < 48) return `${hours}h ago`
  return `${Math.round(hours / 24)}d ago`
}

export function runStamp(runId: string): string {
  const match = /^(\d{8})T(\d{6})-/.exec(runId)
  if (!match) return runId
  const [, day, time] = match
  return `${day.slice(0, 4)}-${day.slice(4, 6)}-${day.slice(6, 8)} ${time.slice(0, 2)}:${time.slice(2, 4)}:${time.slice(4, 6)}`
}

export function runSuffix(runId: string): string {
  const parts = runId.split('-')
  return parts[parts.length - 1] ?? ''
}

/** `expect` in the fixture manifest is either a string or a per-scenario map. */
export function expectLabel(expect: unknown): string {
  if (typeof expect === 'string') return expect
  if (expect && typeof expect === 'object') {
    const entries = Object.entries(expect as Record<string, string>)
    return entries.map(([key, value]) => (key === 'default' ? value : `${key}: ${value}`)).join(' · ')
  }
  return '—'
}

export function entries(record?: Record<string, string> | null): [string, string][] {
  if (!record) return []
  return Object.entries(record)
}

export function recordKey(record?: Record<string, string> | null): string {
  if (!record) return 'null'
  return JSON.stringify(Object.entries(record).sort())
}

export function statusTone(status?: string | null): 'pass' | 'fail' | 'warn' | 'neutral' {
  switch (status) {
    case 'pass':
      return 'pass'
    case 'fail':
      return 'fail'
    case 'unsupported':
    case 'inconclusive':
      return 'warn'
    default:
      return 'neutral'
  }
}
