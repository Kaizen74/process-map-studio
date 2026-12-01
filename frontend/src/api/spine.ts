// API_CONTRACT.md → Stages and common steps (R1a; DECISIONS 118).
import type { ProposalView, Spine, SpineKind } from "../lib/spine";
import { request } from "./request";

const enc = encodeURIComponent;

export interface StageBody {
  name?: string;
  starts_when?: string;
  ends_when?: string;
  order?: number;
}

export interface SpineStepBody {
  name?: string;
  kind?: SpineKind;
  milestone?: string;
  after_id?: string | null;
  local?: boolean;
  order?: number;
}

export const getSpine = (engagementId: string) => request<Spine>(`/engagements/${enc(engagementId)}/spine`);
export const addStage = (engagementId: string, body: StageBody) =>
  request<Spine>(`/engagements/${enc(engagementId)}/stages`, { method: "POST", body });
export const updateStage = (stageId: string, body: StageBody) =>
  request<Spine>(`/stages/${enc(stageId)}`, { method: "PATCH", body });
export const deleteStage = (stageId: string) => request<Spine>(`/stages/${enc(stageId)}`, { method: "DELETE" });
export const lockStage = (stageId: string) => request<Spine>(`/stages/${enc(stageId)}/lock`, { method: "POST" });
export const addSpineStep = (stageId: string, body: SpineStepBody) =>
  request<Spine>(`/stages/${enc(stageId)}/steps`, { method: "POST", body });
export const updateSpineStep = (stepId: string, body: SpineStepBody) =>
  request<Spine>(`/spine-steps/${enc(stepId)}`, { method: "PATCH", body });
export const deleteSpineStep = (stepId: string) =>
  request<Spine>(`/spine-steps/${enc(stepId)}`, { method: "DELETE" });

// Claude proposes the common steps (R1c; DECISIONS 120).
export const getProposal = (stageId: string) => request<ProposalView>(`/stages/${enc(stageId)}/proposal`);
export const proposeSteps = (stageId: string, body: { source_ids: string[]; checklist: string[] }) =>
  request<{ job_id: string; stage_id: string }>(`/stages/${enc(stageId)}/propose`, { method: "POST", body });
export const addProposedSteps = (stageId: string, steps: number[]) =>
  request<Spine>(`/stages/${enc(stageId)}/proposal/use`, { method: "POST", body: { steps } });
