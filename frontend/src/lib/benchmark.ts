import type { BenchmarkArm, BenchmarkRow, BenchmarkSummary } from './types'

/**
 * The benchmark file schema follows the `powercut benchmark` writer. This module
 * reads the fields it knows about from either the current layout (`summary.arms`)
 * or the earlier one (`summary.baseline_results`, `public_status`, …) and never
 * invents a value: anything absent normalises to null and renders as "—".
 */
export interface NormalizedArm {
  n: number | null
  pass: number | null
  fail: number | null
  unsupported: number | null
  inconclusive: number | null
  failedPoints: number | null
  repaired: number | null
  regressions: number | null
  turns: number | null
  inferenceS: number | null
  verificationS: number | null
  inputTokens: number | null
  outputTokens: number | null
  costUsd: number | null
  functionalFailures: number | null
}

function pick(...values: (number | null | undefined)[]): number | null {
  for (const value of values) {
    if (typeof value === 'number' && Number.isFinite(value)) return value
  }
  return null
}

export function normalizeArm(arm?: BenchmarkArm | null): NormalizedArm | null {
  if (!arm) return null
  const status = arm.status ?? null
  const counted = (key: string) => pick(status?.[key], arm[key as keyof BenchmarkArm] as number | undefined)
  return {
    n: pick(arm.n, (counted('pass') ?? 0) + (counted('fail') ?? 0) + (counted('unsupported') ?? 0) + (counted('inconclusive') ?? 0)),
    pass: counted('pass'),
    fail: counted('fail'),
    unsupported: counted('unsupported'),
    inconclusive: counted('inconclusive'),
    failedPoints: pick(arm.failed_points),
    repaired: pick(arm.repaired),
    regressions: pick(arm.regressions, arm.regression),
    turns: pick(arm.turns),
    inferenceS: pick(arm.inference_s),
    verificationS: pick(arm.verification_s),
    inputTokens: pick(arm.input_tokens),
    outputTokens: pick(arm.output_tokens),
    costUsd: pick(arm.cost_usd, arm.cli_estimated_usd),
    functionalFailures: pick(arm.functional_failures),
  }
}

export interface Arms {
  generated: NormalizedArm | null
  baseline: NormalizedArm | null
  powercut: NormalizedArm | null
}

export function readArms(summary?: BenchmarkSummary | null): Arms {
  if (!summary) return { generated: null, baseline: null, powercut: null }
  const groups = summary.arms
  return {
    generated: normalizeArm(groups?.generated ?? summary.generated_results),
    baseline: normalizeArm(groups?.baseline ?? summary.baseline_results),
    powercut: normalizeArm(groups?.powercut ?? summary.powercut_results),
  }
}

export function headline(summary?: BenchmarkSummary | null) {
  if (!summary) return null
  return {
    generated: summary.generated_total ?? summary.generated ?? null,
    functional: summary.generated_functional ?? summary.functional_passes ?? null,
    rate: summary.generated_functional_rate ?? summary.functional_pass_rate ?? null,
    crashFailures: summary.generated_with_crash_failures ?? summary.crash_failures ?? null,
    eligible: summary.eligible_evaluated ?? null,
  }
}

export interface NormalizedRow {
  task: string
  arm: string
  status: string | null
  functional: boolean | null
  publicStatus: string | null
  heldoutStatus: string | null
  failed: number | null
  boundaries: number | null
  repaired: boolean
  regression: boolean
  turns: number | null
  inferenceS: number | null
  verificationS: number | null
  inputTokens: number | null
  outputTokens: number | null
  costUsd: number | null
  model: string | null
  publicRun: string | null
  heldoutRun: string | null
}

export function normalizeRow(row: BenchmarkRow): NormalizedRow {
  const status =
    row.status ??
    (row.final_pass === true ? 'pass' : row.final_pass === false ? 'inconclusive' : null)
  return {
    task: row.task,
    arm: row.arm,
    status,
    functional: typeof row.functional === 'boolean' ? row.functional : null,
    publicStatus: row.status_public ?? row.public_status ?? null,
    heldoutStatus: row.status_heldout ?? row.heldout_status ?? null,
    failed: pick(row.failed_points_public, row.failed_points),
    boundaries: pick(row.boundaries),
    repaired: row.repaired === true,
    regression: row.regression === true,
    turns: pick(row.turns),
    inferenceS: pick(row.inference_s),
    verificationS: pick(row.verification_s),
    inputTokens: pick(row.input_tokens),
    outputTokens: pick(row.output_tokens),
    costUsd: pick(row.cost_usd, row.cli_estimated_usd),
    model: typeof row.model_reported === 'string' ? row.model_reported : null,
    publicRun: row.verification_run ?? row.public_run ?? null,
    heldoutRun: row.heldout_run ?? null,
  }
}
