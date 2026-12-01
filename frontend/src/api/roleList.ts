// API_CONTRACT.md → A role list per unit (R1d; DECISIONS 121).
import type { FamiliesApplied, FamiliesPreview, RoleList } from "../lib/roleList";
import { request } from "./request";

const enc = encodeURIComponent;

export const getRoleList = (engagementId: string) => request<RoleList>(`/engagements/${enc(engagementId)}/role-list`);
export const setLanesFromList = (engagementId: string, on: boolean) =>
  request<RoleList>(`/engagements/${enc(engagementId)}/role-list`, { method: "PUT", body: { lanes_from_list: on } });
export const mapRolePhrase = (phraseId: string, body: { role_id: string | null; dismiss?: boolean }) =>
  request<RoleList>(`/role-phrases/${enc(phraseId)}`, { method: "PUT", body });
export const previewFamilies = (engagementId: string, file: unknown) =>
  request<FamiliesPreview>(`/engagements/${enc(engagementId)}/role-families/preview`, {
    method: "POST",
    body: { file },
  });
export const importFamilies = (engagementId: string, file: unknown, refs: string[]) =>
  request<FamiliesApplied>(`/engagements/${enc(engagementId)}/role-families`, { method: "POST", body: { file, refs } });
