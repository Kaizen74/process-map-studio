// A role list per unit (PRD §3.21, R1d; DECISIONS 121): shapes.
import type { Role } from "../api/types";

export interface RolePhrase {
  id: string;
  phrase: string;
  status: "open" | "mapped";
  role_id: string | null;
  /** The steps of the current draft still waiting for this phrase. */
  waiting: number;
}

export interface RoleList {
  lanes_from_list: boolean;
  families_linked: number;
  phrases: RolePhrase[];
  placed?: number | null;
}

export interface FamilyPreview {
  ref: string;
  name: string;
  headcount: number;
  titles: string[];
  lane: { role_id: string; name: string; how: "family" | "name" } | null;
  /** Job titles that already name another lane: they stay with it (DECISIONS 131). */
  taken?: TakenTitle[];
}

export interface TakenTitle {
  title: string;
  lane: string;
}

export interface FamiliesPreview {
  country: string;
  families: FamilyPreview[];
}

export interface FamiliesApplied {
  roles: Role[];
  added: number;
  linked: number;
  taken?: TakenTitle[];
  /** Lanes given their Compass role from the family's anchor role in Org Modeling. */
  anchored?: number;
}

/** "“Shift Supervisor” stays with the Shift supervisor lane." */
export function takenLine(taken: TakenTitle[]): string {
  return taken.map((t) => `“${t.title}” stays with the ${t.lane} lane.`).join(" ");
}

/** What an import did, in one line. */
export function importedLine(done: FamiliesApplied): string {
  const anchored = done.anchored
    ? ` ${done.anchored} ${done.anchored === 1 ? "lane takes its" : "lanes take their"} Compass role from Org Modeling.`
    : "";
  const taken = done.taken && done.taken.length > 0 ? ` ${takenLine(done.taken)}` : "";
  return `Imported: ${done.added} ${done.added === 1 ? "lane" : "lanes"} added, ${done.linked} linked. Lanes from this list only is on.${anchored}${taken}`;
}

/** What importing a family will do, in words. */
export function familyAction(family: FamilyPreview): string {
  if (!family.lane) return "adds a lane";
  return family.lane.how === "family" ? `updates ${family.lane.name}` : `links ${family.lane.name}`;
}
