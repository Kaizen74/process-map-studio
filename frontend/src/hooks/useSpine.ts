import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getJob } from "../api/draft";
import {
  addProposedSteps,
  addSpineStep,
  addStage,
  deleteSpineStep,
  deleteStage,
  getProposal,
  getSpine,
  lockStage,
  proposeSteps,
  updateSpineStep,
  updateStage,
  type SpineStepBody,
  type StageBody,
} from "../api/spine";
import type { Spine } from "../lib/spine";

// Stages and common steps (R1a; DECISIONS 118). Every change returns the whole spine.
const spineKey = (engagementId: string) => ["engagements", engagementId, "spine"] as const;

export function useSpine(engagementId: string) {
  return useQuery({ queryKey: spineKey(engagementId), queryFn: () => getSpine(engagementId) });
}

function useSpineChange<V>(engagementId: string, change: (vars: V) => Promise<Spine>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSuccess: (spine) => client.setQueryData(spineKey(engagementId), spine),
  });
}

export const useAddStage = (engagementId: string) =>
  useSpineChange(engagementId, (body: StageBody) => addStage(engagementId, body));
export const useEditStage = (engagementId: string) =>
  useSpineChange(engagementId, ({ id, body }: { id: string; body: StageBody }) => updateStage(id, body));
export const useRemoveStage = (engagementId: string) => useSpineChange(engagementId, (id: string) => deleteStage(id));
export const useLockStage = (engagementId: string) => useSpineChange(engagementId, (id: string) => lockStage(id));
export const useAddSpineStep = (engagementId: string) =>
  useSpineChange(engagementId, ({ stageId, body }: { stageId: string; body: SpineStepBody }) =>
    addSpineStep(stageId, body),
  );
export const useEditSpineStep = (engagementId: string) =>
  useSpineChange(engagementId, ({ id, body }: { id: string; body: SpineStepBody }) => updateSpineStep(id, body));
export const useRemoveSpineStep = (engagementId: string) =>
  useSpineChange(engagementId, (id: string) => deleteSpineStep(id));

// --- Claude proposes the common steps (R1c; DECISIONS 120) -----------------------------------
const proposalKey = (stageId: string) => ["stages", stageId, "proposal"] as const;
const POLL_MS = 1000;

export function useProposal(stageId: string, enabled = true) {
  return useQuery({ queryKey: proposalKey(stageId), queryFn: () => getProposal(stageId), enabled });
}

/** The proposal job: started, followed until it ends, then the proposal asked again. */
export function useProposeSteps(stageId: string) {
  const client = useQueryClient();
  const [jobId, setJobId] = useState<string | null>(null);
  const start = useMutation({
    mutationFn: (body: { source_ids: string[]; checklist: string[] }) => proposeSteps(stageId, body),
    onSuccess: (s) => setJobId(s.job_id),
  });
  const job = useQuery({
    queryKey: ["jobs", jobId ?? ""],
    queryFn: () => getJob(jobId ?? ""),
    enabled: Boolean(jobId),
    refetchInterval: (q) =>
      q.state.data && (q.state.data.status === "done" || q.state.data.status === "failed") ? false : POLL_MS,
  });
  const status = job.data?.status;
  const finished = status === "done" || status === "failed";
  useEffect(() => {
    if (finished) void client.invalidateQueries({ queryKey: proposalKey(stageId) });
  }, [client, stageId, finished]);
  return {
    start: (body: { source_ids: string[]; checklist: string[] }) => {
      setJobId(null);
      start.mutate(body);
    },
    running: start.isPending || (Boolean(jobId) && !finished),
    outcome:
      finished && job.data
        ? { failed: status === "failed", message: (status === "failed" ? job.data.error : job.data.message) ?? "" }
        : null,
    error: start.error,
  };
}

/** Add the proposed steps Eric ticked to the stage. */
export function useAddProposedSteps(engagementId: string, stageId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (steps: number[]) => addProposedSteps(stageId, steps),
    onSuccess: (spine) => {
      client.setQueryData(spineKey(engagementId), spine);
      void client.invalidateQueries({ queryKey: proposalKey(stageId) });
    },
  });
}
