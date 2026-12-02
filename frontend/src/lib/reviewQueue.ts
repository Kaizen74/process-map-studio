// The review queue of a draft on common steps (PRD §3.21, R2d; DECISIONS 126): shapes and
// plain words. The server ranks the items; this only words the line above them.

export type ReviewItemKind =
  | "decision_rights"
  | "role_conflict"
  | "no_evidence"
  | "candidate"
  | "partial"
  | "low_confidence";

export interface ReviewItem {
  kind: ReviewItemKind;
  title: string;
  detail: string;
  element_id: string | null;
  code: string | null;
}

export interface ReviewQueue {
  spine_mode: boolean;
  total: number;
  limit: number;
  items: ReviewItem[];
  rejected_claims: number;
}

/** "3 items need you, the most important first." · "20 of 34 shown, the most important first." */
export function queueLine(queue: ReviewQueue): string {
  if (queue.total === 0) return "Nothing needs you here: confirm the remaining steps under What to do next.";
  if (queue.total > queue.items.length)
    return `${queue.items.length} of ${queue.total} shown, the most important first. The next ones appear as you settle these.`;
  return `${queue.total} ${queue.total === 1 ? "item needs" : "items need"} you, the most important first.`;
}

/** "2 facts failed a check and were kept off the map." */
export function rejectedLine(count: number): string {
  return `${count} ${count === 1 ? "fact" : "facts"} failed a check and ${count === 1 ? "was" : "were"} kept off the map.`;
}
