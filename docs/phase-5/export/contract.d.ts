/** ISOBAR static read API v1. SHA-256 covers exact UTF-8 file bytes including the final LF. */
export type Digest = string;
export type IsoDate = string;
export type UtcInstant = string;
export type Mode = "public" | "local";
export type Strike = "50" | "70" | "90";
export type RiskWeight = "0.00" | "0.10" | "0.25" | "0.50" | "1.00";
export type Policy = "none" | "constant" | "full" | "windfor_residual" | "neural";
export interface Resource { path: string; sha256: Digest; bytes: number }
export interface Release { manifest: "v1/manifest.json"; sha256: Digest }
export interface Catalog {
  schema: "isobar.catalog/1";
  modes: Mode[];
  runs: { run_id: string; index: Resource }[];
}
interface Study {
  run_id: string;
  study_revision: string;
  methodology: "v1.2";
  snapshot_utc: UtcInstant;
  predictors_sha256: Digest;
}
export interface Index extends Study {
  schema: "isobar.replay/1";
  access: Mode;
  status: "archived" | "stale";
  status_reason: string;
  eligible_dates: IsoDate[];
  default_date: IsoDate;
  dates: { date: IsoDate; case_role: string; periods: number; cutoff_utc: UtcInstant; artifact: Resource }[];
  benchmarks: Resource;
  provenance: Resource;
  release_time_utc: UtcInstant;
  release_time_scope: string;
  scope: string;
  units: { generation: string; price: string; revenue: string };
  model: "windfor_residual";
}
interface Quantiles { p10: number; p50: number; p90: number }
export interface Period {
  utc: UtcInstant;
  local: string;
  sp: number;
  basis_mwh: number | null;
  generation: Quantiles & { cdf: {q: number; value: number}[] };
  price: Quantiles & { negative_paths: number };
}
export interface GridPoint {
  hedge_pct: number;
  mean_revenue: number;
  es_loss: number;
  efficient: boolean;
}
export type FrozenChoice = Omit<GridPoint, "efficient"> & { var_loss: number; utility: number };
export interface PathSettlement {
  contract_mwh: number[];
  imbalance_mwh: number[];
  cashout_gbp: number[];
  revenue_gbp: number[];
}
export interface Path {
  id: string;
  generation_mwh: number[];
  price_gbp_mwh: number[];
  settlements: Record<Strike, Record<RiskWeight, PathSettlement>>;
}
export interface Day extends Study {
  schema: "isobar.day/1";
  date: IsoDate;
  cutoff_utc: UtcInstant;
  scope: "qualified historical origin";
  model: "windfor_residual";
  evidence_class: "simulated_forecast";
  basis_access: "restricted" | "local";
  periods: Period[];
  scenario_summary: { eligible_donors: number; drawn_donors: number; dst_fallback: boolean };
  scenarios: {
    count: number;
    access: "restricted" | "local";
    paths: Path[];
    counterexample: null | { scenario_id: string; utc: UtcInstant; sp: number };
  };
  decision: Record<Strike, { grid: GridPoint[]; choice: Record<RiskWeight, FrozenChoice> }>;
  asof_proof: {
    source: "WINDFOR"; published_no_later_than_cutoff: boolean; earliest_publish_utc: UtcInstant;
    latest_publish_utc: UtcInstant; native_to_delivery_offset_minutes: [0,30]; asof_snapshot_utc: UtcInstant;
  };
  assumptions: {
    national_share: string; generation: string; basis: string; strikes_gbp_mwh: number[];
    risk_weights: number[]; tail_mass: number;
  };
  sources: {
    decisions_sha256: Digest; frontiers_sha256: Digest; scenario_sha256: Digest;
    scenarios_file_sha256: Digest; predictors_sha256: Digest;
  };
  quantile_method: string;
}
interface Comparison {policy: Policy; reference: Policy; difference: number; low: number; high: number}
export interface Metrics extends Study {
  schema: "isobar.metrics/1";
  evidence_class: "realised_historical_aggregate";
  days: number; slots: number; tail_days: number; first: IsoDate; last: IsoDate; excluded_days: number;
  confidence: number; block_days: number; replicates: number; status: "inconclusive";
  terms: { strike: number; risk_weight: number };
  unit: string;
  policies: { id: Policy; label: string; mean_revenue: number; var_loss: number; es_loss: number; utility: number }[];
  comparisons: Comparison[]; primary: Comparison;
  validation: {
    days: number; periods: number;
    scores: {
      model: "windfor_residual" | "neural" | "seasonal"; target: "G" | "P"; offset: "combined" | "offset_0" | "offset_30";
      pinball: number; crps: number; coverage90: number;
    }[];
  };
  stress: {negative_price_days: number; negative_price_slots: number};
  source_sha256: Digest; ledger_sha256: Digest;
}
export interface Provenance extends Study {
  schema: "isobar.evidence/1";
  units: {generation: string; price: string; revenue: string};
  notes: string[];
  sources: {
    id: string; title: string; url: string; revision: string; sha256: Digest; attribution: string;
    licence?: string; hash_scope?: string; snapshot_utc?: UtcInstant; availability?: string;
    archive_bulk_acquisition_utc?: [UtcInstant,UtcInstant];
  }[];
  frozen_file_sha256: Record<"decisions.jsonl" | "frontiers.jsonl" | "scenarios.jsonl", Digest>;
}
