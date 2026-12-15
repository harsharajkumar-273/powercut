import { useMemo } from 'react'

export function CodeBlock({
  code,
  highlight = [],
  caption,
  maxHeight = '32rem',
  emptyLabel = 'no content',
}: {
  code?: string | null
  highlight?: number[]
  caption?: string
  maxHeight?: string
  emptyLabel?: string
}) {
  const lines = useMemo(() => (code ?? '').replace(/\n$/, '').split('\n'), [code])
  const marked = useMemo(() => new Set(highlight), [highlight])
  if (!code) {
    return (
      <div className="rounded-md border border-dashed border-line px-3 py-4 text-center text-[11.5px] text-ink-faint">
        {emptyLabel}
      </div>
    )
  }
  return (
    <div className="min-w-0 overflow-hidden rounded-md border border-line bg-surface">
      {caption ? (
        <div className="flex items-center justify-between border-b border-line bg-raised/60 px-3 py-1.5">
          <span className="font-mono text-[11px] text-ink-soft">{caption}</span>
          <span className="num text-[10.5px] text-ink-faint">{lines.length} lines</span>
        </div>
      ) : null}
      <div className="overflow-auto" style={{ maxHeight }}>
        <pre className="min-w-max py-1 font-mono text-[11.5px] leading-[1.55]">
          {lines.map((line, index) => {
            const lineNo = index + 1
            const hot = marked.has(lineNo)
            return (
              <div
                key={lineNo}
                className={`flex ${hot ? 'bg-warn-soft' : ''}`}
              >
                <span
                  className={`num sticky left-0 w-[3.1rem] shrink-0 select-none border-r px-2 text-right ${
                    hot
                      ? 'border-warn/40 bg-warn-soft text-warn'
                      : 'border-line bg-raised/40 text-ink-faint'
                  }`}
                >
                  {lineNo}
                </span>
                <span className={`whitespace-pre px-3 ${hot ? 'text-ink' : 'text-ink-soft'}`}>
                  {line === '' ? ' ' : line}
                </span>
              </div>
            )
          })}
        </pre>
      </div>
    </div>
  )
}

type DiffLine = { kind: 'add' | 'del' | 'ctx' | 'hunk' | 'meta'; text: string; oldNo?: number; newNo?: number }

function parsePatch(patch: string): DiffLine[] {
  const out: DiffLine[] = []
  let oldNo = 0
  let newNo = 0
  for (const raw of patch.split('\n')) {
    if (raw.startsWith('@@')) {
      const match = /@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(raw)
      if (match) {
        oldNo = Number(match[1])
        newNo = Number(match[2])
      }
      out.push({ kind: 'hunk', text: raw })
      continue
    }
    if (raw.startsWith('---') || raw.startsWith('+++') || raw.startsWith('diff ') || raw.startsWith('index ')) {
      out.push({ kind: 'meta', text: raw })
      continue
    }
    if (raw.startsWith('+')) {
      out.push({ kind: 'add', text: raw.slice(1), newNo })
      newNo += 1
      continue
    }
    if (raw.startsWith('-')) {
      out.push({ kind: 'del', text: raw.slice(1), oldNo })
      oldNo += 1
      continue
    }
    if (raw.startsWith(' ') || raw === '') {
      if (raw === '' && out.length === 0) continue
      out.push({ kind: 'ctx', text: raw.slice(1), oldNo, newNo })
      oldNo += 1
      newNo += 1
      continue
    }
    out.push({ kind: 'ctx', text: raw })
  }
  return out
}

export function DiffView({
  patch,
  maxHeight = '30rem',
  emptyLabel = 'no patch recorded',
}: {
  patch?: string | null
  maxHeight?: string
  emptyLabel?: string
}) {
  const lines = useMemo(() => (patch ? parsePatch(patch.replace(/\n$/, '')) : []), [patch])
  if (!patch || lines.length === 0) {
    return (
      <div className="rounded-md border border-dashed border-line px-3 py-4 text-center text-[11.5px] text-ink-faint">
        {emptyLabel}
      </div>
    )
  }
  const adds = lines.filter((l) => l.kind === 'add').length
  const dels = lines.filter((l) => l.kind === 'del').length
  return (
    <div className="min-w-0 overflow-hidden rounded-md border border-line">
      <div className="flex items-center justify-between border-b border-line bg-raised/60 px-3 py-1.5">
        <span className="font-mono text-[11px] text-ink-soft">store.patch</span>
        <span className="flex items-center gap-2 text-[10.5px]">
          <span className="num font-mono text-pass">+{adds}</span>
          <span className="num font-mono text-fail">−{dels}</span>
        </span>
      </div>
      <div className="overflow-auto bg-surface" style={{ maxHeight }}>
        <pre className="min-w-max font-mono text-[11.5px] leading-[1.55]">
          {lines.map((line, index) => {
            const bg =
              line.kind === 'add'
                ? 'bg-pass-soft'
                : line.kind === 'del'
                  ? 'bg-fail-soft'
                  : line.kind === 'hunk'
                    ? 'bg-accent-soft'
                    : ''
            const fg =
              line.kind === 'add'
                ? 'text-pass'
                : line.kind === 'del'
                  ? 'text-fail'
                  : line.kind === 'hunk'
                    ? 'text-accent'
                    : line.kind === 'meta'
                      ? 'text-ink-faint'
                      : 'text-ink-soft'
            const sign =
              line.kind === 'add' ? '+' : line.kind === 'del' ? '−' : line.kind === 'meta' ? ' ' : ' '
            return (
              <div key={index} className={`flex ${bg}`}>
                <span className="num w-[2.6rem] shrink-0 border-r border-line/60 px-1.5 text-right text-ink-faint">
                  {line.oldNo ?? ''}
                </span>
                <span className="num w-[2.6rem] shrink-0 border-r border-line/60 px-1.5 text-right text-ink-faint">
                  {line.newNo ?? ''}
                </span>
                <span className={`w-[1.1rem] shrink-0 text-center ${fg}`}>{sign}</span>
                <span className={`whitespace-pre pr-3 ${fg}`}>{line.text === '' ? ' ' : line.text}</span>
              </div>
            )
          })}
        </pre>
      </div>
    </div>
  )
}
