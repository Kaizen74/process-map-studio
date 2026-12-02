import { useState } from "react";
import { Link, useParams } from "react-router";
import type { DraftState, Job, Readiness, RefreshChanges, SignalStrength, StoppedDraft } from "../../api/types";
import { Button, Card, Chip, Dialog, ErrorState, SignalMeter, Skeleton } from "../../components/common";
import { useDeleteStoppedDraft, useDraft, useDraftEstimate, useStartDraft } from "../../hooks/useDraft";
import { useEngagement, useReadiness } from "../../hooks/useEngagements";
import { useVersions } from "../../hooks/useVersions";
import { checklistSummary, draftChecklist, estimateLines, groupDigits } from "../../lib/draft";
import { engagementPath } from "../../lib/engagementSteps";
import { copyDetailsOf, messageOf } from "../../lib/errors";
import { plural } from "../../lib/format";
import { EngagementProblem } from "../engagement/EngagementProblem";
import { RejectedClaimsList } from "./RejectedClaimsList";
import { SourceBreakdownTable } from "./SourceBreakdownTable";
import { StageStepper } from "./StageStepper";
import "./draft.css";

function Checklist({ engagementId, readiness }: { engagementId: string; readiness: Readiness }) {
  const items = draftChecklist(readiness);
  return (
    <Card title="Before drafting" description={checklistSummary(items)}>
      <ul className="draft-checklist">
        {items.map((item) => (
          <li key={item.key} className="draft-checklist__item">
            <span>{item.label}</span>
            <span className="draft-checklist__status">
              {!item.done && (
                <Link to={item.to === "settings" ? "/settings" : engagementPath(engagementId, "sources")}>
                  {item.action}
                </Link>
              )}
              {item.done ? (
                <Chip tone="good">Done</Chip>
              ) : (
                <Chip dashed>{item.required ? "To do" : "Recommended"}</Chip>
              )}
            </span>
          </li>
        ))}
      </ul>
      {readiness.missing.length > 0 && (
        <div className="draft-missing">
          <p>
            <strong>Still needed:</strong>
          </p>
          <ul>
            {readiness.missing.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </div>
      )}
      {readiness.recommended && readiness.recommended.length > 0 && (
        <div className="draft-missing">
          <p>
            <strong>Recommended, not required:</strong>
          </p>
          <ul>
            {readiness.recommended.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </div>
      )}
      {readiness.signal && (
        <div className="draft-signal">
          <SignalMeter signal={readiness.signal} />
        </div>
      )}
    </Card>
  );
}

/** What drafting now would probably cost (deep review item 5); quiet if it can't be worked out. */
function CostEstimate({ engagementId }: { engagementId: string }) {
  const estimate = useDraftEstimate(engagementId, true);
  if (estimate.isError) {
    return <p className="draft-note">The cost of this draft couldn't be estimated. Drafting still works.</p>;
  }
  if (!estimate.data) return null;
  const lines = estimateLines(estimate.data);
  return (
    <div className="draft-cost">
      <p className="draft-note">{lines.cost}</p>
      {lines.limit && (
        <p className="draft-cost__limit" role="status">
          {lines.limit} <Link to="/settings">Open Settings</Link>
        </p>
      )}
    </div>
  );
}

function Counters({ job }: { job: Job }) {
  return (
    <dl className="draft-counters" aria-live="polite">
      <div>
        <dt>Claims verified</dt>
        <dd className="mono">{job.claims.verified}</dd>
      </div>
      <div>
        <dt>Rejected</dt>
        <dd className="mono">{job.claims.rejected}</dd>
      </div>
      <div>
        <dt>Tokens used so far</dt>
        <dd className="mono">
          {groupDigits((job.usage?.input_tokens ?? 0) + (job.usage?.output_tokens ?? 0))}
        </dd>
      </div>
    </dl>
  );
}

function Progress({ job }: { job: Job }) {
  const pct = Math.round(job.progress * 100);
  return (
    <div className="draft-progress">
      <p className="draft-progress__label" role="status">
        {job.status === "queued" ? "Waiting to start…" : `${job.stage || "Starting"}…`}
      </p>
      <div
        className="draft-progress__bar"
        role="progressbar"
        aria-label="Drafting progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
      >
        <span className="draft-progress__fill" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

/** What the latest refresh drafted differently: drift between runs is shown, never silent. */
function RefreshChangesNote({ changes }: { changes: RefreshChanges }) {
  const same = changes.new_steps.length + changes.no_longer_drafted.length + changes.renamed.length === 0;
  return (
    <section className="draft-refresh" aria-labelledby="draft-refresh-title">
      <h3 id="draft-refresh-title">What the refresh changed</h3>
      <p>
        {changes.kept === 0
          ? "You hadn't reviewed any steps, so every step was drafted again."
          : `The ${plural(changes.kept, "step")} you reviewed stayed exactly as they were.`}
      </p>
      {same ? (
        <p>The steps you hadn't reviewed came out the same as before.</p>
      ) : (
        <>
          <p>Among the steps you hadn't reviewed, compared with the draft before the refresh:</p>
          <ul className="how-to">
            {changes.new_steps.length > 0 && <li>New: {changes.new_steps.join(", ")}</li>}
            {changes.no_longer_drafted.length > 0 && (
              <li>No longer drafted: {changes.no_longer_drafted.join(", ")}</li>
            )}
            {changes.renamed.length > 0 && (
              <li>Renamed: {changes.renamed.map((r) => `${r.before} → ${r.after}`).join(", ")}</li>
            )}
          </ul>
          <p className="draft-note">Look at these on the map before you confirm them.</p>
        </>
      )}
    </section>
  );
}

function Summary({
  engagementId,
  state,
  signal,
}: {
  engagementId: string;
  state: DraftState;
  signal: SignalStrength | null | undefined;
}) {
  const { version, summary } = state;
  if (!version || !summary) return null;
  // DECISIONS 81, 83, 85: what drafting set aside because it is about another flow.
  const asideClaims = summary.outside_flow ?? 0;
  const asideQuestions = summary.outside_flow_questions ?? 0;
  const aside = [
    asideClaims ? plural(asideClaims, "claim") : "",
    asideQuestions ? plural(asideQuestions, "question") : "",
  ].filter(Boolean);
  return (
    <Card
      title={`Draft ${version.label}`}
      description={`Built from ${plural(summary.verified, "checked claim")}. Nothing is published until you have reviewed every step.`}
    >
      <dl className="draft-summary">
        <div>
          <dt>Steps drafted</dt>
          <dd className="mono">{summary.steps}</dd>
        </div>
        <div>
          <dt>Needs check</dt>
          <dd className="mono">{summary.needs_check}</dd>
        </div>
        <div>
          <dt>Rejected claims</dt>
          <dd className="mono">{summary.rejected}</dd>
        </div>
        <div>
          <dt>Open questions</dt>
          <dd className="mono">{summary.open_questions}</dd>
        </div>
        {aside.length > 0 && (
          <div>
            <dt>Other flows</dt>
            <dd className="mono">{asideClaims + asideQuestions}</dd>
          </div>
        )}
      </dl>
      {aside.length > 0 && (
        <p className="draft-note">
          {aside.join(" and ")} in your documents are about another flow, so they are kept off this map.{" "}
          <Link to={`${engagementPath(engagementId, "review")}?tab=outside`}>See them under Outside this flow</Link>
        </p>
      )}
      <SourceBreakdownTable sources={summary.sources ?? []} />
      {signal && (
        <div className="draft-signal">
          <SignalMeter signal={signal} />
        </div>
      )}
      {state.last_refresh && <RefreshChangesNote changes={state.last_refresh} />}
      {summary.steps === 0 ? (
        <div className="draft-missing" role="status">
          <p>
            No steps could be drafted: nothing in these sources described a step that passed every check. Add a process
            document or another interview, check that each speaker is mapped to the right role, then draft again. The
            rejected claims below show what was set aside and why.
          </p>
          <p>
            The map still shows where the process starts and ends. You can also add the steps yourself on{" "}
            <Link to={engagementPath(engagementId, "review")}>Review</Link>, each from a passage in your sources.
          </p>
        </div>
      ) : (
        <div className="draft-start">
          <Link className="btn btn--primary" to={engagementPath(engagementId, "review")}>
            Start reviewing
          </Link>
          <p className="draft-note">Confirm, edit or reject each step on the map. Steps you review are never changed by a refresh.</p>
        </div>
      )}
    </Card>
  );
}

/**
 * A draft that stopped part-way (R2e; DECISIONS 127): what it kept, and deleting it. Try again
 * carries on from the stage that stopped; it is never shown as a map.
 */
function StoppedDraftCard({
  engagementId,
  stopped,
  onTryAgain,
}: {
  engagementId: string;
  stopped: StoppedDraft;
  onTryAgain: (() => void) | null;
}) {
  const remove = useDeleteStoppedDraft(engagementId);
  const [asking, setAsking] = useState(false);
  return (
    <Card title={`Draft ${stopped.label} stopped at ${stopped.stage_name}`}>
      <div className="stack">
        <p>
          Kept: what Claude read from {plural(stopped.sources_read, "source")}, with{" "}
          {plural(stopped.claims_kept, "checked fact")}. Try again carries on from {stopped.stage_name}; it
          doesn't read the documents again or pay for them twice. A stopped draft can't be reviewed or published.
        </p>
        <div className="draft-start">
          {onTryAgain && (
            <Button variant="primary" onClick={onTryAgain}>
              Try again
            </Button>
          )}
          <Button
            onClick={() => {
              remove.reset();
              setAsking(true);
            }}
          >
            Delete the stopped draft…
          </Button>
        </div>
      </div>
      <Dialog
        open={asking}
        title="Delete the stopped draft?"
        description="What Claude read for it is deleted too, so the next draft reads every source again and costs as much as the first time."
        onClose={() => setAsking(false)}
        actions={
          <>
            <Button onClick={() => setAsking(false)}>Cancel</Button>
            <Button
              variant="danger"
              onClick={() => remove.mutate(undefined, { onSuccess: () => setAsking(false) })}
            >
              {remove.isPending ? "Deleting…" : "Delete"}
            </Button>
          </>
        }
      >
        {remove.isError && (
          <p className="field__error" role="alert">
            {messageOf(remove.error)}
          </p>
        )}
      </Dialog>
    </Card>
  );
}

/** Draft (PRD §5.4): readiness checklist, Create draft map, stage stepper and live counters. */
export function DraftScreen() {
  const { engagementId = "" } = useParams();
  const engagement = useEngagement(engagementId);
  const readiness = useReadiness(engagementId);
  const draft = useDraft(engagementId);
  const versions = useVersions(engagementId);
  const start = useStartDraft(engagementId);
  const [startError, setStartError] = useState<unknown>(null);

  if (engagement.isError) {
    return <EngagementProblem error={engagement.error} onRetry={() => void engagement.refetch()} />;
  }

  const state = draft.data;
  const job = state?.job ?? null;
  const running = job?.status === "queued" || job?.status === "running";
  const failed = job?.status === "failed";
  const hasDraft = Boolean(state?.version);
  const stopped = running ? null : (state?.stopped ?? null);

  function create() {
    setStartError(null);
    start.mutate(undefined, { onError: setStartError });
  }

  return (
    <main className="screen" aria-labelledby="draft-title">
      <div>
        <h1 id="draft-title">Draft</h1>
        <p className="screen__intro">
          Claude reads every source and drafts the claims the map is built from. Every quote, number and role is
          checked against your documents; anything that fails is set aside and never reaches the map.
        </p>
      </div>

      {(draft.isPending || readiness.isPending) && (
        <div className="stack" aria-busy="true">
          <Skeleton height="120px" />
          <Skeleton height="48px" />
        </div>
      )}
      {draft.isError && (
        <ErrorState
          title="The draft couldn't be loaded"
          message={messageOf(draft.error)}
          details={copyDetailsOf(draft.error)}
          onRetry={() => void draft.refetch()}
        />
      )}

      {!running && state && (
        <Summary
          engagementId={engagementId}
          state={state}
          signal={versions.data?.find((v) => v.id === state.version?.id)?.signal}
        />
      )}
      {!running && state?.version && (
        <RejectedClaimsList engagementId={engagementId} versionId={state.version.id} />
      )}

      {/* With a draft in place, the checklist only appears when something is missing again. */}
      {!running && readiness.data && (!hasDraft || !readiness.data.ready_to_draft) && (
        <Checklist engagementId={engagementId} readiness={readiness.data} />
      )}

      {!running && !failed && !stopped && draft.isSuccess && (
        <div className="draft-start">
          <Button variant={hasDraft ? "secondary" : "primary"} onClick={create}>
            {start.isPending ? "Starting…" : hasDraft ? "Draft again from sources" : "Create draft map"}
          </Button>
          <p className="draft-note">
            {hasDraft
              ? "Replaces this draft. Nothing has been reviewed yet, so nothing you've done is lost."
              : "Takes a few minutes. You can leave this screen; drafting carries on."}
          </p>
          {readiness.data?.ready_to_draft && <CostEstimate engagementId={engagementId} />}
        </div>
      )}
      {startError !== null && (
        <p className="field__error" role="alert">
          {messageOf(startError)}
        </p>
      )}

      {job && (running || failed) && (
        <Card title={running ? "Drafting" : "Drafting stopped"}>
          <div className="stack">
            {running && <Progress job={job} />}
            <StageStepper stages={job.stages} />
            <Counters job={job} />
          </div>
        </Card>
      )}
      {job && failed && (
        <ErrorState
          title={stopped ? `The draft stopped at ${stopped.stage_name}` : "The draft couldn't be finished"}
          message={job.error}
          details={`draft job · ${job.id}`}
          onRetry={create}
        />
      )}
      {stopped && <StoppedDraftCard engagementId={engagementId} stopped={stopped} onTryAgain={failed ? null : create} />}
    </main>
  );
}
