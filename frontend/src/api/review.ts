import { request } from "./request";
import type { AcceptedSteps, AuditEntry, ElementDetail, Layout, MergeProposal, NextSteps, Question, SegmentPage } from "./types";
import type { NewStepBody } from "../lib/addStep";
import type { StepPatch } from "../lib/stepForm";
import type { AsView } from "../lib/views";
import type { ChoosableWorkType, DataMove, GraphEdge, PaperDecider, SystemOfRecord } from "../lib/mapTypes";

const enc = encodeURIComponent;

// API_CONTRACT.md → Draft (layout) and Review (phase P5). The graph itself: api/draft.ts.
/** R0 (DECISIONS 117): phases to draw folded, and whether steps with no lane are listed apart. */
export interface LayoutOptions {
  fold?: readonly string[];
  aside?: boolean;
}

/** The map's layout: one view (§3.12.11), optionally with the other view's steps ghosted. */
export const getLayout = (versionId: string, view?: AsView, showOther = false, options: LayoutOptions = {}) => {
  const parts = view ? [`view=${view}`, ...(showOther ? ["show_other=1"] : [])] : [];
  if (options.fold && options.fold.length > 0) parts.push(`fold=${options.fold.map(enc).join(",")}`);
  if (options.aside) parts.push("aside=1");
  const query = parts.length > 0 ? `?${parts.join("&")}` : "";
  return request<Layout>(`/versions/${enc(versionId)}/layout${query}`);
};

export const getElement = (elementId: string) => request<ElementDetail>(`/elements/${enc(elementId)}`);

/** The page of a source that holds one passage (the source viewer opened from evidence). */
export const listSegmentsAround = (sourceId: string, segmentId: string, pageSize = 200) =>
  request<SegmentPage>(`/sources/${enc(sourceId)}/segments?around=${enc(segmentId)}&page_size=${pageSize}`);

// What is left before publishing, and the one-click actions (2026-10-28).
export const getNextSteps = (versionId: string) => request<NextSteps>(`/versions/${enc(versionId)}/next-steps`);

/** Accept the unreviewed steps that need nothing fixed as drafted (the whole map or one phase). */
export const acceptRemaining = (versionId: string, phaseId?: string) =>
  request<AcceptedSteps>(`/versions/${enc(versionId)}/accept-remaining`, {
    method: "POST",
    ...(phaseId ? { body: { phase_id: phaseId } } : {}),
  });

export const discardSuggestions = (versionId: string) =>
  request<{ discarded: number }>(`/versions/${enc(versionId)}/images/discard-suggestions`, { method: "POST" });

// Review actions (phase P6).
export type ReviewAction = "confirm" | "reject" | "restore";

export const reviewElement = (elementId: string, action: ReviewAction) =>
  request<ElementDetail>(`/elements/${enc(elementId)}/${action}`, { method: "POST" });

/** Edit a step: only the fields sent change (PATCH /elements/{eid}). */
export const updateElement = (elementId: string, patch: Partial<StepPatch>) =>
  request<ElementDetail>(`/elements/${enc(elementId)}`, { method: "PATCH", body: patch });

/** Confirm or change a step's work type (PUT /elements/{eid}/work-type; V3b). */
export const setWorkType = (elementId: string, workType: ChoosableWorkType) =>
  request<ElementDetail>(`/elements/${enc(elementId)}/work-type`, {
    method: "PUT",
    body: { work_type: workType, confirm: true },
  });

/** §3.20: the decider named in the documents (PUT /elements/{eid}/paper-decider); null clears. */
export const setPaperDecider = (
  elementId: string,
  body: { status: PaperDecider["status"] | null; role_id?: string | null; segment_id?: string | null },
) => request<ElementDetail>(`/elements/${enc(elementId)}/paper-decider`, { method: "PUT", body });

/** §3.20: the step's system of record (PUT /elements/{eid}/system-of-record); null clears. */
export const setSystemOfRecord = (
  elementId: string,
  body: { status: SystemOfRecord["status"] | null; role_id?: string | null; other?: string },
) => request<ElementDetail>(`/elements/${enc(elementId)}/system-of-record`, { method: "PUT", body });

/** §3.20: how the data moves at a handoff (PUT …/edges/{edge_id}/data-move); null = not known. */
/** A field left out is left as it is (DECISIONS 113: `check` is what checks the data). */
export const setDataMove = (
  versionId: string,
  edgeId: string,
  body: { data_move?: DataMove | null; check?: string },
) => request<GraphEdge>(`/versions/${enc(versionId)}/edges/${enc(edgeId)}/data-move`, { method: "PUT", body });

/** Add a missing step: Eric's own, observed with passages or recommended with a reference. */
export const addStep = (versionId: string, body: NewStepBody) =>
  request<ElementDetail>(`/versions/${enc(versionId)}/elements`, { method: "POST", body });

// The workbench tabs (phase P6).
export const listQuestions = (versionId: string) => request<Question[]>(`/versions/${enc(versionId)}/questions`);

export const setQuestionStatus = (questionId: string, status: "open" | "answered") =>
  request<Question>(`/questions/${enc(questionId)}`, { method: "PATCH", body: { status } });

export const listMergeProposals = (versionId: string) =>
  request<MergeProposal[]>(`/versions/${enc(versionId)}/merge-proposals`);

export type MergeChoice = "accepted" | "rejected" | "split";

export const decideMerge = (proposalId: string, decision: MergeChoice) =>
  request<MergeProposal>(`/merge-proposals/${enc(proposalId)}/decision`, { method: "POST", body: { decision } });

export const getAudit = (versionId: string) => request<AuditEntry[]>(`/versions/${enc(versionId)}/audit`);
