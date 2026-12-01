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
