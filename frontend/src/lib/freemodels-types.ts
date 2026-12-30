export interface BenchmarkResult {
  /** The route has no tier, so a pass does not qualify it for Smart. */
  benchmark_only?: boolean;
  rate_limited?: boolean;
  requeued?: boolean;
  router?: string;
  model_id?: string;
  upstream_id?: string | null;
  passed?: boolean;
  tool_call?: boolean;
  tool_result?: boolean;
  /** Right answers of 3; null when the tasks were not asked or not answered. */
  tasks?: number | null;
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
  /** With a `since` poll: the index in all results where this tail starts. */
  results_from?: number;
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
  /** It may cost money: its price is unknown, or `pricing` is paid. */
  assumed?: boolean;
  /** The user keeps it out of Smart. */
  stopped?: boolean;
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
  /** The user moved the route to this model. */
  moved?: boolean;
}

export interface FreeModel {
  id: string;
  label: string;
  available: boolean;
  tier?: string | null;
  /** Set by the user; it wins over the tier of the provider and the tests. */
  chosen_tier?: string | null;
  group?: number;
  pinned?: boolean;
  routes?: RouteCandidate[];
  smart_routes?: RouteCandidate[];
  strategy?: string[];
  /** Models whose routes the user moved here. */
  merged?: { id: string; label: string }[];
}

/** One route, or every route of a named model. */
export type Movable = { id: string } | { router: string; model_id: string }
