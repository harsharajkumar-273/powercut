export type RunStatus = 'pass' | 'fail' | 'unsupported' | 'inconclusive'
export type CellStatus = RunStatus | 'running'

export interface RunRow {
  run_id: string
  target: string
  kind: string
  scenario: string
  status: RunStatus
  points: number
  failures: number
  created_at: string | null
  duration_s: number | null
  source_sha256: string
  has_repair?: boolean
  repair_verified?: boolean
}

export interface TargetEntry {
  name: string
  kind: string
  label: string
  expect: unknown
  why: string
  path: string
  source: string | null
}

export interface Health {
  powercut: string
  sandbox: {
    docker: { ok: boolean; detail: string }
    local: { ok: boolean; detail: string }
  }
  nexus: { ok: boolean; detail: string }
  runs: number
  benchmarks: number
}

export interface TraceOp {
  op: string
  path: string
  phase?: string
  index?: number
  line?: number
  bytes?: number
  offset?: number
  length?: number
  src?: string
  flags?: number
}

export interface Attempt {
  status: RunStatus
  reason?: string | null
  acknowledged?: boolean
  stable?: boolean
  recovered?: (Record<string, string> | null)[]
  allowed?: Record<string, string>[]
  missing?: Record<string, string>
  corrupted?: Record<string, string>
  resurrected?: Record<string, string>
  unexpected?: Record<string, string>
  unreadable?: boolean
  storage_unreadable?: boolean
  errors?: string[]
  lost_records?: string[]
  signal?: string | null
  readonly?: string
  files?: unknown[]
  duration_s?: number
  observed?: { status: string; detail?: string | null }
}

export interface BoundaryPoint {
  index: number
  point_id: string
  status: RunStatus
  reproducible?: boolean
  boundary?: { boundary: string; signal: string }
  event?: TraceOp
  line?: number
  attempts: Attempt[]
  recovered?: (Record<string, string> | null)[] | null
  expected?: Record<string, string>[]
  lost_records?: string[]
  reason?: string | null
}

export interface CheckRecord {
  status: RunStatus
  reason?: string | null
  changed?: string[]
  files?: string[]
  digest?: string
  gap?: string[]
  traced?: string[]
  acknowledged?: boolean
  stable?: boolean
  missing?: Record<string, string>
  corrupted?: Record<string, string>
  resurrected?: Record<string, string>
  unexpected?: Record<string, string>
  unreadable?: boolean
  storage_unreadable?: boolean
  lost_records?: string[]
  errors?: string[]
  recovered?: (Record<string, string> | null)[]
  allowed?: Record<string, string>[]
  ack?: string
  exit_code?: number
}

export interface ScenarioOperation {
  kind: string
  payload?: Record<string, string>
}

export interface Scenario {
  name: string
  notes: string
  initial?: Record<string, string>
  operation?: ScenarioOperation
  session?: unknown
  allowed_recovery?: Record<string, string>[]
  protected?: Record<string, string>
  deleted?: Record<string, string>
  contract_sha256?: string
}

export interface Report {
  schema?: number
  run_id?: string
  target: {
    name: string
    kind: string
    source_sha256: string
    source_lines: number
    source_bytes?: number
  }
  fault_model: {
    name: string
    signal: string
    boundary: string
    scope?: string
    power_loss: boolean
    note: string
  }
  scenario?: Scenario
  environment?: Record<string, string>
  checks?: Record<string, CheckRecord>
  timing?: {
    plain_save_s: number | null
    traced_save_s: number | null
    overhead_ratio?: number
    total_s: number
  }
  trace?: TraceOp[]
  points?: BoundaryPoint[]
  status: RunStatus
  detail?: string | null
  summary?: {
    status: RunStatus
    counts: Record<string, number>
    tested: number
    failures: string[]
  }
  sandbox?: {
    mode?: string
    detail?: string
    image?: string
    image_digest?: string
    engine_fingerprint?: string
  }
  meta?: {
    created_at?: string
    command?: string
    scenario?: string
    repeats?: number
    powercut_version?: string
    reproduce?: string
  }
  wall_s?: number
}

export interface CandidateArm {
  run_id: string
  status: RunStatus
  counts: Record<string, number>
  detail?: string | null
  [key: string]: unknown
}

export interface RepairCandidate {
  iteration: number
  verified: boolean
  public: CandidateArm
  heldout: CandidateArm | null
  source_sha256: string
  cost_usd: number
  agent: {
    model_reported: string
    input_tokens: number
    output_tokens: number
    duration_api_ms: number
    wall_s: number
    turns: number
  }
}

export interface RepairSummary {
  verified: boolean
  iterations: number
  spent_usd: number
  model_reported: string
  duration_s?: number
  candidates: RepairCandidate[]
}

export interface RunDetail {
  run_id: string
  report: Report
  repair: RepairSummary | null
  artifacts: string[]
}

/** Benchmark files are written by `powercut benchmark`; the shape is versioned by
 *  the tool, so it is read permissively and normalised in lib/benchmark.ts. */
export interface BenchmarkRow {
  task: string
  arm: string
  started_at?: string | null
  functional?: boolean
  status?: RunStatus | null
  final_pass?: boolean
  status_public?: RunStatus | null
  status_heldout?: RunStatus | null
  public_status?: RunStatus | null
  heldout_status?: RunStatus | null
  failed_points?: number
  failed_points_public?: number | null
  failed_points_heldout?: number | null
  boundaries?: number
  repaired?: boolean
  regression?: boolean
  turns?: number
  input_tokens?: number | null
  output_tokens?: number | null
  inference_s?: number | null
  verification_s?: number | null
  cost_usd?: number | null
  cli_estimated_usd?: number | null
  model_reported?: string
  verification_run?: string
  public_run?: string
  heldout_run?: string | null
  [key: string]: unknown
}

export interface BenchmarkArm {
  n?: number | null
  final_pass?: number
  status?: Record<string, number>
  pass?: number
  fail?: number
  unsupported?: number
  inconclusive?: number
  functional_failures?: number
  failed_points?: number
  repaired?: number
  regressions?: number
  regression?: number
  turns?: number
  input_tokens?: number | null
  output_tokens?: number | null
  cost_usd?: number | null
  cli_estimated_usd?: number | null
  inference_s?: number | null
  verification_s?: number | null
  [key: string]: unknown
}

export interface BenchmarkSummary {
  generated?: number
  generated_total?: number
  functional_passes?: number
  generated_functional?: number
  eligible_evaluated?: number
  functional_pass_rate?: number | null
  generated_functional_rate?: number | null
  crash_failures?: number
  generated_with_crash_failures?: number
  arms?: Record<string, BenchmarkArm>
  generated_results?: BenchmarkArm
  baseline_results?: BenchmarkArm
  powercut_results?: BenchmarkArm
  methodology?: Record<string, unknown>
  limitations?: string[]
  [key: string]: unknown
}

export interface BenchmarkListRow {
  run_id: string
  status: string
  tasks: number
  limit: number | null
  turns: number | null
  summary: BenchmarkSummary | null
  started?: string | null
}

export interface BenchmarkDetail {
  run_id: string
  status: string
  limit: number
  turns: number
  rows: BenchmarkRow[]
  summary?: BenchmarkSummary
  duration_s?: number
  mode?: string
  max_usd?: number | null
  nexus?: unknown
  spent_usd?: number | null
  started_at?: string | null
  finished_at?: string | null
  [key: string]: unknown
}

export interface ScanPointEvent {
  event: 'point.start' | 'point.result'
  index: number
  point_id: string
  op?: string
  path?: string
  line?: number
  status?: RunStatus
  lost_records?: number
  reproducible?: boolean
}

export interface ScanEvent {
  event:
    | 'phase'
    | 'trace'
    | 'point.start'
    | 'point.result'
    | 'warning'
    | 'done'
    | 'complete'
    | 'error'
    | 'closed'
  phase?: string
  count?: number
  overhead_ratio?: number
  coverage_gap?: string[]
  detail?: string
  run_id?: string
  status?: string
  index?: number
  point_id?: string
  op?: string
  path?: string
  line?: number
  lost_records?: number
  reproducible?: boolean
}

export interface JobState {
  job_id: string
  status: 'running' | 'complete' | 'failed'
  run_id: string | null
  events: ScanEvent[]
}

/** `repair/iteration-N/verification.json` */
export interface VerificationArm {
  status: RunStatus
  detail?: string | null
  functional?: string
  acknowledged?: string
  boundaries?: number
  counts?: Record<string, number>
  failures?: string[]
  unreached?: { point_id: string; status: string }[]
  timing?: {
    plain_save_s?: number
    traced_save_s?: number
    total_s?: number
    overhead_ratio?: number
  }
}

export interface VerificationFile {
  public: VerificationArm
  heldout: VerificationArm | null
}

/** `repair/iteration-N/agent.json` — what the Nexus agent actually reported. */
export interface AgentFile {
  turns?: number
  model_reported?: string
  requested_model?: string
  tools?: string[]
  mcp_servers?: string[]
  cost_usd?: number
  input_tokens?: number
  output_tokens?: number
  cache_read_tokens?: number
  duration_api_ms?: number
  model_usage?: Record<string, unknown>
  steps?: unknown[]
  is_error?: boolean
  stop_reason?: string
  agent?: string
  mode?: string
  gateway?: string
  nexus_cli?: string
  wall_s?: number
  exit_code?: number
  routing_note?: string
  /** Backend model ids the gateway reported per message, with message counts. */
  models_observed?: Record<string, { messages: number; input_tokens: number; output_tokens: number }>
  prompt_sha256?: string
  text_sha256?: string
  reply_chars?: number
  events_artifact?: string
}
