import { Link } from "react-router";
import { Button, ErrorState } from "../../components/common";
import { useReviewQueue } from "../../hooks/useReviewQueue";
import { copyDetailsOf, messageOf } from "../../lib/errors";
import { engagementPath } from "../../lib/engagementSteps";
import { queueLine, rejectedLine, type ReviewItem } from "../../lib/reviewQueue";

const COMMON_STEPS = "common-steps-title";

/**
 * The review queue (PRD §3.21, R2d; DECISIONS 126): on a draft made on common steps, at most 20
 * things that need Eric, ranked by the server, each opening its step or the common steps. Shown
 * only in spine mode; every other draft is reviewed as before.
 */
export function ReviewQueuePanel({
  versionId,
  engagementId,
  onSelect,
}: {
  versionId: string;
  engagementId: string;
  onSelect: (elementId: string) => void;
}) {
  const queue = useReviewQueue(versionId);
  if (queue.isError) {
    return (
      <ErrorState
        title="The review queue couldn't be loaded"
        message={messageOf(queue.error)}
        details={copyDetailsOf(queue.error)}
        onRetry={() => void queue.refetch()}
      />
    );
  }
  if (!queue.data || !queue.data.spine_mode) return null;
  const data = queue.data;

  function open(item: ReviewItem) {
    if (item.element_id) onSelect(item.element_id);
    else document.getElementById(COMMON_STEPS)?.scrollIntoView?.({ block: "start" });
  }

  return (
    <section className="review-queue" aria-labelledby="review-queue-title">
      <h2 id="review-queue-title" className="review-queue__title">
        Review queue
      </h2>
      <p className="review-queue__line">{queueLine(data)}</p>
      {data.items.length > 0 && (
        <ol className="review-queue__list" aria-label="Items to review, most important first">
          {data.items.map((item, n) => (
            <li key={`${item.kind}-${item.element_id ?? item.code ?? n}-${n}`} className="review-queue__item">
              <p className="review-queue__item-title">{item.title}</p>
              <p className="review-queue__detail">{item.detail}</p>
              <div>
                <Button variant="link" onClick={() => open(item)}>
                  {item.element_id ? "Open the step" : "Go to Common steps"}
                </Button>
              </div>
            </li>
          ))}
        </ol>
      )}
      {data.rejected_claims > 0 && (
        <p className="review-queue__line">
          {rejectedLine(data.rejected_claims)}{" "}
          <Link to={`${engagementPath(engagementId, "review")}?tab=rejected`}>See them under Rejected claims</Link>
        </p>
      )}
    </section>
  );
}
