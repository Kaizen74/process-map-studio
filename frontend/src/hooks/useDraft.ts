import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import {
  deleteStoppedDraft,
  getDraft,
  getDraftEstimate,
  getOutsideFlow,
  getRefreshCheck,
  getRejectedClaims,
  startDraft,
  startRefresh,
} from "../api/draft";
import type { DraftState } from "../api/types";

const draftKey = (engagementId: string) => ["engagements", engagementId, "draft"] as const;
const estimateKey = (engagementId: string) => ["draft-estimate", engagementId] as const;
const rejectedKey = (versionId: string) => ["versions", versionId, "rejected-claims"] as const;
const outsideKey = (versionId: string) => ["versions", versionId, "outside-flow"] as const;

/** How often to look again while a draft is being made in the background. */
export const DRAFT_POLL_MS = 1000;

const drafting = (state: DraftState | undefined) =>
  state?.job?.status === "queued" || state?.job?.status === "running";

/** The latest draft job and the current draft (API_CONTRACT.md → Draft). */
export function useDraft(engagementId: string) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: draftKey(engagementId),
    queryFn: () => getDraft(engagementId),
    refetchInterval: (q) => (drafting(q.state.data) ? DRAFT_POLL_MS : false),
  });
  // When a draft finishes, the guided path, the Home card, the versions (and their signal
  // strength) and the AI usage change too.
  const running = drafting(query.data);
  const wasRunning = useRef(running);
  useEffect(() => {
    if (wasRunning.current && !running) {
      void client.invalidateQueries({ queryKey: ["engagements", engagementId, "readiness"] });
      void client.invalidateQueries({ queryKey: ["engagements", engagementId, "versions"] });
      void client.invalidateQueries({ queryKey: ["engagements"], exact: true });
      void client.invalidateQueries({ queryKey: ["settings", "usage"] });
      // A real draft's token use sharpens the next estimate.
      void client.invalidateQueries({ queryKey: ["draft-estimate"] });
    }
    wasRunning.current = running;
  }, [client, engagementId, running]);
  return query;
}

export function useStartDraft(engagementId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => startDraft(engagementId),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: draftKey(engagementId) });
      void client.invalidateQueries({ queryKey: ["engagements", engagementId, "readiness"] });
    },
  });
}

/** Delete a stopped draft (R2e; DECISIONS 127). */
export function useDeleteStoppedDraft(engagementId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => deleteStoppedDraft(engagementId),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: draftKey(engagementId) });
      void client.invalidateQueries({ queryKey: estimateKey(engagementId) });
    },
  });
}

/** What drafting now would probably cost; asked again each time the Draft screen opens. */
export function useDraftEstimate(engagementId: string, enabled: boolean) {
  return useQuery({
    queryKey: estimateKey(engagementId),
    queryFn: () => getDraftEstimate(engagementId),
    enabled,
    staleTime: 0,
  });
}

/** Refresh the current draft from its sources; progress shows on the Draft screen. */
export function useStartRefresh(engagementId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (versionId: string) => startRefresh(versionId),
    onSettled: () => void client.invalidateQueries({ queryKey: draftKey(engagementId) }),
  });
}

/** Asked each time the Refresh dialog opens: Settings may have changed since the last look. */
export function useRefreshCheck(versionId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["versions", versionId, "refresh-check"],
    queryFn: () => getRefreshCheck(versionId),
    enabled,
    staleTime: 0,
    gcTime: 0,
  });
}

export function useRejectedClaims(versionId: string | null) {
  return useQuery({
    queryKey: rejectedKey(versionId ?? ""),
    queryFn: () => getRejectedClaims(versionId ?? ""),
    enabled: Boolean(versionId),
  });
}

/** Checked claims about another flow (DECISIONS 81), listed so nothing is dropped silently. */
export function useOutsideFlow(versionId: string | null) {
  return useQuery({
    queryKey: outsideKey(versionId ?? ""),
    queryFn: () => getOutsideFlow(versionId ?? ""),
    enabled: Boolean(versionId),
  });
}
