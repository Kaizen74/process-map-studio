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
}

export interface FamiliesPreview {
  country: string;
  families: FamilyPreview[];
}

export interface FamiliesApplied {
  roles: Role[];
  added: number;
  linked: number;
}

/** What importing a family will do, in words. */
export function familyAction(family: FamilyPreview): string {
  if (!family.lane) return "adds a lane";
  return family.lane.how === "family" ? `updates ${family.lane.name}` : `links ${family.lane.name}`;
}
