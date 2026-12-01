import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addSpineStep,
  addStage,
  deleteSpineStep,
  deleteStage,
  getSpine,
  lockStage,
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
