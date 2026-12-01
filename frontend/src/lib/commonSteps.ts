// The common steps of a draft (PRD §3.21, R2b; DECISIONS 124): shapes and plain words.

export interface MapStepRef {
  id: string;
  code: string | null;
  name: string;
  kind: string;
  on_map: boolean;
  element_id: string | null;
}

export interface MapStage {
  id: string;
  name: string;
  order: number;
  steps: MapStepRef[];
}

export interface CandidateClaim {
  id: string;
  text: string;
  quote: string;
}

export interface Candidate {
  id: string;
  source: string;
  section: string;
  status: "open" | "new_step" | "detail" | "out";
  resolution: string;
  claims: CandidateClaim[];
}

export interface CommonSteps {
  spine_mode: boolean;
  stages: MapStage[];
  no_evidence: number;
  candidates: Candidate[];
}

export type CandidateChoice =
  | { action: "new_step"; stage_id: string; name: string; kind: string }
  | { action: "detail"; element_id: string }
  | { action: "out" };

/** "6 of 7 common steps are on the map. 1 has no evidence yet." */
export function coverageLine(view: CommonSteps): string {
  const all = view.stages.reduce((n, s) => n + s.steps.length, 0);
  const on = all - view.no_evidence;
  const head = `${on} of ${all} common ${all === 1 ? "step is" : "steps are"} on the map.`;
  if (view.no_evidence === 0) return head;
  return `${head} ${view.no_evidence} ${view.no_evidence === 1 ? "has" : "have"} no evidence yet.`;
}
