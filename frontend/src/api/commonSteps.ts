// API_CONTRACT.md → The common steps of a draft (R2b; DECISIONS 124).
import type { CandidateChoice, CommonSteps } from "../lib/commonSteps";
import { request } from "./request";

const enc = encodeURIComponent;

export const getCommonSteps = (versionId: string) => request<CommonSteps>(`/versions/${enc(versionId)}/common-steps`);
export const decideCandidate = (candidateId: string, choice: CandidateChoice) =>
  request<CommonSteps>(`/spine-candidates/${enc(candidateId)}`, { method: "PUT", body: choice });
