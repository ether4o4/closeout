// Shared API contract types (mirror the FastAPI Pydantic schemas).

export interface AuthStatus {
  authenticated: boolean;
  owner_exists: boolean;
  vault_unlocked: boolean;
  user: { id: number; username: string; display_name?: string } | null;
}

export interface RepoSummary {
  id: number;
  name: string;
  full_name?: string;
  family_id?: number | null;
  visibility: string;
  primary_language?: string | null;
  frameworks: string[];
  platforms: string[];
  stage: string;
  build_status: string;
  test_status: string;
  release_status: string;
  doc_quality?: string | null;
  ship_score?: number | null;
  disposition?: string | null;
  last_commit_at?: string | null;
  is_demo: boolean;
  loc: number;
}

export interface Family {
  id: number;
  canonical_name: string;
  slug: string;
  purpose?: string;
  confidence?: string;
  member_count: number;
  canonical_repository_id?: number | null;
  reusable_components?: string[];
}

export interface Recommendation {
  rank: number;
  repository_id?: number | null;
  name: string;
  score: number;
  why?: string;
  smallest_release?: string;
  largest_blocker?: string;
  estimated_work?: string;
  factors?: Record<string, number>;
  why_not_higher?: string | null;
  ship_score?: number | null;
  stage?: string | null;
}

export interface TodayData {
  ship_next: {
    recommendation_id: number;
    repository_id?: number;
    name: string;
    stage?: string;
    ship_score?: number;
    why?: string;
    estimated_work?: string;
    largest_blocker?: string;
    smallest_release?: string;
    factors?: Record<string, number>;
  } | null;
  next_action: {
    id: number;
    title: string;
    detail?: string;
    category?: string;
    repository_id?: number;
    estimated_effort?: string;
  } | null;
  changes_since_scan: { readiness_changes: any[]; note: string };
  portfolio_risk: RiskItem[];
}

export interface RiskItem {
  repository_id?: number;
  family_id?: number;
  name: string;
  kind: string;
  severity: string;
  detail?: string;
  path?: string;
}

export interface Blocker {
  kind: string;
  severity: string;
  title: string;
  detail: string;
  evidence: string[];
  blocks_release: boolean;
}

export interface FeatureClaim {
  feature: string;
  truth: string;
  claim_status: string;
  confidence: string;
  rationale: string;
  evidence: { kind: string; label: string; path?: string; supports: boolean }[];
}

export interface Dossier {
  name: string;
  reconstructed_intent: any;
  current_reality: { question: string; ok: boolean; note: string }[];
  feature_truth_table: FeatureClaim[];
  claim_vs_reality: { claim: string; status: string; rationale: string; evidence: any[] }[];
  blockers: Blocker[];
  largest_blocker?: Blocker | null;
  smallest_credible_release: string;
  completion_plan: any[];
  honesty: { findings: any[] };
  scores: Record<string, number>;
}

export interface Job {
  id: number;
  repository_id?: number | null;
  mode: string;
  status: string;
  objective?: string;
  command?: string;
  approved: boolean;
  exit_code?: number | null;
  changed_files: string[];
  security_findings: any[];
  result?: Record<string, any> | null;
  error?: string | null;
}

export interface IntentItem {
  id: number;
  category: string;
  statement: string;
  status: string;
  project_hint?: string | null;
  confidence?: string | null;
  reviewed: boolean;
  signals: string[];
}

export interface Decision {
  id: number;
  statement: string;
  status: string;
  source?: string;
  reasoning?: string;
  repository_id?: number | null;
  family_id?: number | null;
  implemented: boolean;
  decided_on?: string | null;
}

export const STAGE_COLORS: Record<string, string> = {
  idea: "pill-muted",
  prototype: "pill-muted",
  alpha: "pill-amber",
  beta: "pill-cobalt",
  releasable: "pill-emerald",
  released: "pill-emerald",
  archived: "pill-red",
};

export const STATUS_COLORS: Record<string, string> = {
  passing: "pill-emerald",
  failing: "pill-red",
  unknown: "pill-muted",
  no_build: "pill-muted",
  none: "pill-muted",
};

export function scoreColor(score?: number | null): string {
  if (score == null) return "var(--text-3)";
  if (score >= 70) return "var(--emerald)";
  if (score >= 50) return "var(--cobalt)";
  if (score >= 35) return "var(--amber)";
  return "var(--red)";
}
