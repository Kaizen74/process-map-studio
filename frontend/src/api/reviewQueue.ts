// API_CONTRACT.md → GET /api/versions/{vid}/review-queue (R2d; DECISIONS 126).
import type { ReviewQueue } from "../lib/reviewQueue";
import { request } from "./request";

export const getReviewQueue = (versionId: string) =>
  request<ReviewQueue>(`/versions/${encodeURIComponent(versionId)}/review-queue`);
