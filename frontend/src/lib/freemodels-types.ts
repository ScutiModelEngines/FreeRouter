// FreeModels types shared by the copied UI helpers. The typed API (src/api/types.ts, task 2C) owns the API contract and re-exports these.
export interface BenchmarkResult {
  rate_limited?: boolean;
  requeued?: boolean;
  router?: string;
  model_id?: string;
  upstream_id?: string | null;
  passed?: boolean;
  tool_call?: boolean;
  tool_result?: boolean;
  attempts?: number;
  first_ms?: number | null;
  total_ms?: number | null;
  cooldown_until?: number | null;
  error?: string | null;
}

export interface BenchmarkSnapshot {
  state?: string;
  resume_at?: number | null;
  started_at?: number;
  finished_at?: number | null;
  id?: string;
  can_continue?: boolean;
  attempted?: number;
  max_requests?: number;
  parallel?: number;
  planned_routes?: number | null;
  results?: readonly BenchmarkResult[];
}

export interface RouteCandidate {
  router: string;
  model_id: string;
  upstream_id?: string | null;
  tier?: string | null;
  smart_eligible?: boolean;
  available?: boolean;
  free_verified?: boolean;
  free_verified_until?: number | null;
  pricing?: string;
  pricing_source?: string | null;
  pricing_checked_at?: number | null;
  benchmark_only?: boolean;
  assumed?: boolean;
  recent_success_rate?: number | null;
  median_latency_ms?: number | null;
  first_token_ms?: number | null;
  last_used_at?: number | null;
  last_success_at?: number | null;
  cooled?: boolean;
  cooldown_until?: number | null;
  status?: string;
  reason?: string;
  qualified?: boolean;
  exact?: boolean;
  imported?: boolean;
  assignment_expired?: boolean;
  catalog_name?: string | null;
}

export interface FreeModel {
  id: string;
  label: string;
  available: boolean;
  tier?: string | null;
  group?: number;
  pinned?: boolean;
  routes?: RouteCandidate[];
  smart_routes?: RouteCandidate[];
  strategy?: string[];
}
