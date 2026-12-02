import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { decideCandidate, getCommonSteps } from "../api/commonSteps";
import type { CandidateChoice } from "../lib/commonSteps";

// The common steps of a draft (R2b; DECISIONS 124).
const key = (versionId: string) => ["versions", versionId, "common-steps"] as const;

export function useCommonSteps(versionId: string) {
  return useQuery({ queryKey: key(versionId), queryFn: () => getCommonSteps(versionId) });
}

/** Decide a group of facts that fit no step; detail of a step changes that step's evidence and
 * a new common step changes the spine, so both are asked again. */
export function useDecideCandidate(versionId: string, engagementId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, choice }: { id: string; choice: CandidateChoice }) => decideCandidate(id, choice),
    onSuccess: (view) => {
      client.setQueryData(key(versionId), view);
      void client.invalidateQueries({ queryKey: ["versions", versionId] });
      void client.invalidateQueries({ queryKey: ["engagements", engagementId, "spine"] });
    },
  });
}
