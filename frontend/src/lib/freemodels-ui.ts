// Pure FreeModels Connections controls, shared with the Node tests.
export const ROUTER_LABELS: Record<string, string> = {omniroute: "OmniRoute", freellmapi: "FreeLLMAPI", opencode: "OpenCode", freeclaudecode: "FreeClaudeCode", openllm: "OpenLLM", ninerouter: "9Router"};

import type { BenchmarkResult, BenchmarkSnapshot, FreeModel, RouteCandidate } from "./freemodels-types";
export type { BenchmarkResult, BenchmarkSnapshot, RouteCandidate } from "./freemodels-types";

export function activeTierRoutes(tier: FreeModel) {
  return (tier.routes ?? []).filter((route) => !route.cooled);
}

export function routingDetails(routes: RouteCandidate[]) {
  const active = routes.filter((route) => !route.cooled);
  return {
    active,
    cooling: routes.filter((route) => route.cooled),
    verified: active.filter((route) => !route.assumed).length,
  };
}

export function statusTotals(tiers: FreeModel[], models: FreeModel[]) {
  const pinned = models.filter((model) => model.pinned);
  return {
    ready: tiers.filter((tier) => tier.available).length,
    tiers: tiers.length,
    routes: tiers.reduce((total, tier) => total + activeTierRoutes(tier).length, 0),
    pinnedReady: pinned.filter((model) => model.available).length,
    pinned: pinned.length,
  };
}

export function benchmarkProgress(snapshot: BenchmarkSnapshot) {
  const results = snapshot.results ?? [];
  let limit: BenchmarkResult | undefined;
  for (const result of results) {
    if (result.rate_limited) limit = result;
  }
  const router = limit?.router;
  const settled = results.filter((result) => !result.rate_limited && !result.requeued);
  const passed = settled.filter((result) => result.passed).length;
  return {
    tested: settled.length,
    passed,
    failed: settled.length - passed,
    planned: snapshot.planned_routes ?? 0,
    active: snapshot.state === "running" && !snapshot.resume_at,
    limitRouter: router ? ROUTER_LABELS[router] ?? router : router,
  };
}

export function routeMatches(candidate: RouteCandidate, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [candidate.router, ROUTER_LABELS[candidate.router] ?? "", candidate.model_id,
    candidate.upstream_id ?? "", candidate.tier ?? ""].join(" ").toLowerCase().includes(needle);
}
