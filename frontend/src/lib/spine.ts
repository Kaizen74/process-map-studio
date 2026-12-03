// Stages and common steps (PRD §3.21, R1a; DECISIONS 116, 118): shapes and plain words.

export type SpineKind = "activity" | "decision" | "approval";

export interface SpineStep {
  id: string;
  /** S-nn, given when the stage is locked; null before. */
  code: string | null;
  name: string;
  kind: SpineKind | string;
  order: number;
  milestone: string;
  /** The one unit this step belongs to ("" = every unit). */
  local_to: string;
}

export interface Stage {
  id: string;
  name: string;
  order: number;
  starts_when: string;
  ends_when: string;
  locked_at: string | null;
  steps: SpineStep[];
  /** ST-1 when the stage came from the Capability Compass hand-off (DECISIONS 131). */
  compass_ref?: string | null;
}

export interface Spine {
  stages: Stage[];
  max_steps: number;
  /** The number the next code takes (a draft made before may already hold lower codes). */
  codes_from: number;
}

export const SPINE_KINDS: readonly { value: SpineKind; label: string }[] = [
  { value: "activity", label: "Activity" },
  { value: "decision", label: "Decision" },
  { value: "approval", label: "Approval" },
];

export function kindWord(kind: string): string {
  return SPINE_KINDS.find((k) => k.value === kind)?.label ?? kind;
}

export function code(number: number): string {
  return `S-${String(number).padStart(2, "0")}`;
}

/** What locking a stage will do, in one sentence. */
export function lockSentence(stage: Stage, codesFrom: number): string {
  const n = stage.steps.length;
  const first = code(codesFrom);
  const last = code(codesFrom + n - 1);
  return (
    `Its ${n} steps get the codes ${first} to ${last}, in this order. After the lock, steps can be renamed or ` +
    "added, but never removed, retyped, reordered or recoded: the codes will travel to other units and apps."
  );
}

/** When the engagement's draft already gave codes, the common steps start after them. */
export function codesNote(codesFrom: number): string {
  if (codesFrom <= 1) return "";
  return (
    `This engagement already gives the codes up to ${code(codesFrom - 1)} to its map's steps, so the common ` +
    `steps will start at ${code(codesFrom)}. For codes starting at S-01, start a new engagement for this value stream.`
  );
}

// --- Claude proposes the common steps (R1c; DECISIONS 120) -----------------------------------

export interface ProposalEvidence {
  source_id: string;
  filename: string;
  segment_id: string;
  anchor: string;
  quote: string;
}

export interface ProposedStep {
  n: number;
  name: string;
  kind: SpineKind | string;
  milestone: string;
  evidence: ProposalEvidence[];
}

export interface ChecklistResult {
  item: string;
  mentioned: boolean;
  evidence: ProposalEvidence | null;
}

export interface Proposal {
  job_id: string;
  created_at: string;
  model: string;
  instructions: string;
  documents: { source_id: string; filename: string }[];
  steps: ProposedStep[];
  checklist: ChecklistResult[];
  left_out: number;
  used: number[];
}

export interface ProposalCandidate {
  source_id: string;
  filename: string;
  sections: number;
  characters: number;
  linked: boolean;
}

export interface ProposalView {
  stage_id: string;
  documents: ProposalCandidate[];
  max_documents: number;
  max_characters: number;
  price_per_million: { input: number; output: number } | null;
  proposal: Proposal | null;
}

// The same rule as the backend's `spine_proposal.estimate_usd`: an upper bound, not a forecast.
const PROMPT_TOKENS = 2000;
const OUTPUT_TOKENS = 4000;
const TOKENS_PER_CHARACTER = 0.3;

export function proposalCost(characters: number, price: { input: number; output: number }): number {
  const tokensIn = PROMPT_TOKENS + Math.round(characters * TOKENS_PER_CHARACTER);
  return Math.round((tokensIn * price.input + OUTPUT_TOKENS * price.output) / 10_000) / 100;
}

/** "a, b; c" → ["a", "b", "c"]: Eric types the checklist as one line. */
export function checklistItems(text: string): string[] {
  return [...new Set(text.split(/[,;\n]/).map((s) => s.trim()).filter(Boolean))];
}
