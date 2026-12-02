import { useQuery } from "@tanstack/react-query";
import { getReviewQueue } from "../api/reviewQueue";

// The review queue of a draft on common steps (R2d; DECISIONS 126). Refreshed with the rest of
// the review state (refreshReview) and with the common steps (useDecideCandidate).
export function useReviewQueue(versionId: string) {
  return useQuery({
    queryKey: ["versions", versionId, "review-queue"] as const,
    queryFn: () => getReviewQueue(versionId),
  });
}
