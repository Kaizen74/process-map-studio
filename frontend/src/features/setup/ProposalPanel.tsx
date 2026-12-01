import { useState } from "react";
import { Button, CheckboxField, ErrorState, Skeleton, TextField } from "../../components/common";
import { useAddProposedSteps, useProposal, useProposeSteps } from "../../hooks/useSpine";
import { copyDetailsOf, messageOf } from "../../lib/errors";
import { formatDateTime } from "../../lib/format";
import {
  checklistItems,
  kindWord,
  proposalCost,
  type Proposal,
  type ProposalView,
  type Stage,
} from "../../lib/spine";

const thousands = new Intl.NumberFormat("en-GB");

/**
 * Claude proposes a stage's common steps (PRD §3.21, R1c; DECISIONS 120). Eric ticks one to
 * three documents and, if he likes, a milestone checklist; Claude's checked proposal is listed
 * with its quotes; nothing is added to the stage until he ticks the steps to add.
 */
export function ProposalPanel({
  engagementId,
  stage,
  room,
  onClose,
}: {
  engagementId: string;
  stage: Stage;
  /** How many more steps the stage can take. */
  room: number;
  onClose: () => void;
}) {
  const view = useProposal(stage.id);
  const propose = useProposeSteps(stage.id);
  return (
    <section className="proposal" aria-label={`Proposed steps for ${stage.name}`}>
      {view.isError ? (
        <ErrorState
          title="The proposal couldn't be loaded"
          message={messageOf(view.error)}
          details={copyDetailsOf(view.error)}
          onRetry={() => void view.refetch()}
        />
      ) : !view.data ? (
        <div className="stack" aria-busy="true">
          <Skeleton height="24px" />
          <Skeleton height="24px" width="70%" />
        </div>
      ) : (
        <>
          <AskForm view={view.data} propose={propose} />
          {view.data.proposal && !propose.running && (
            <ProposalList
              key={view.data.proposal.job_id}
              engagementId={engagementId}
              stage={stage}
              proposal={view.data.proposal}
              room={room}
            />
          )}
        </>
      )}
      <div className="spine__actions">
        <Button onClick={onClose}>Close the proposal</Button>
      </div>
    </section>
  );
}

function AskForm({ view, propose }: { view: ProposalView; propose: ReturnType<typeof useProposeSteps> }) {
  const [chosen, setChosen] = useState<ReadonlySet<string>>(
    () => new Set(view.documents.filter((d) => d.linked).map((d) => d.source_id)),
  );
  const [checklist, setChecklist] = useState("");
  const picked = view.documents.filter((d) => chosen.has(d.source_id));
  const characters = picked.reduce((n, d) => n + d.characters, 0);
  const tooMany = picked.length > view.max_documents;
  const tooLong = characters > view.max_characters;
  const empty = picked.length > 0 && characters === 0;
  const ready = picked.length > 0 && !tooMany && !tooLong && !empty;

  if (view.documents.length === 0) {
    return (
      <p className="field__help">
        Add an SOP or manual on Sources first: Claude proposes the steps from the documents of this engagement.
      </p>
    );
  }
  const price = view.price_per_million;
  return (
    <form
      className="spine__form"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (!ready || propose.running) return;
        propose.start({ source_ids: picked.map((d) => d.source_id), checklist: checklistItems(checklist) });
      }}
    >
      <fieldset className="proposal__documents">
        <legend>Documents to read (one to three, for example two or three units&apos; SOPs)</legend>
        {view.documents.map((d) => (
          <CheckboxField
            key={d.source_id}
            label={`${d.filename} · ${d.sections === 1 ? "1 section" : `${d.sections} sections`}${d.linked ? " linked to this stage" : ""} · ${thousands.format(d.characters)} characters`}
            checked={chosen.has(d.source_id)}
            onChange={(on) =>
              setChosen((current) => {
                const next = new Set(current);
                if (on) next.add(d.source_id);
                else next.delete(d.source_id);
                return next;
              })
            }
          />
        ))}
      </fieldset>
      <p className="field__help">
        Claude reads only the sections marked Read on Sources, and only those linked to this stage when there are
        any.
      </p>
      <TextField
        label="Industry milestones to check (optional)"
        value={checklist}
        onChange={setChecklist}
        placeholder="For example RCS, FOH"
        help="Separate them with commas. Claude says which the documents mention; it never adds a step for them."
      />
      {picked.length === 0 && <p className="field__help">Tick at least one document.</p>}
      {tooMany && <p className="field__help">Tick at most {view.max_documents} documents.</p>}
      {empty && <p className="field__help">Nothing to read: mark at least one section Read in these documents.</p>}
      {tooLong && (
        <p className="field__help">
          These sections are too long to send at once ({thousands.format(characters)} of at most{" "}
          {thousands.format(view.max_characters)} characters). Mark fewer sections Read, or link only this stage&apos;s
          sections to it.
        </p>
      )}
      {ready && (
        <p className="field__help" role="note">
          Claude reads {thousands.format(characters)} characters.{" "}
          {price
            ? `At today's prices this costs at most about US$${proposalCost(characters, price).toFixed(2)}.`
            : "The price list has no price for the current model, so no cost is shown."}
        </p>
      )}
      {propose.error && (
        <p className="field__error" role="alert">
          {messageOf(propose.error)}
        </p>
      )}
      {propose.running && (
        <p className="field__help" role="status">
          Claude is reading the documents. This usually takes under a minute.
        </p>
      )}
      {propose.outcome && (
        <p className={propose.outcome.failed ? "field__error" : "field__help"} role={propose.outcome.failed ? "alert" : "status"}>
          {propose.outcome.message}
        </p>
      )}
      {ready && !propose.running && (
        <div className="spine__actions">
          <Button type="submit" variant="primary">
            Propose steps
          </Button>
        </div>
      )}
    </form>
  );
}

function ProposalList({
  engagementId,
  stage,
  proposal,
  room,
}: {
  engagementId: string;
  stage: Stage;
  proposal: Proposal;
  room: number;
}) {
  const add = useAddProposedSteps(engagementId, stage.id);
  const used = new Set(proposal.used);
  const [ticked, setTicked] = useState<ReadonlySet<number>>(
    () => new Set(proposal.steps.filter((s) => !used.has(s.n)).map((s) => s.n)),
  );
  const chosen = proposal.steps.filter((s) => ticked.has(s.n) && !used.has(s.n)).map((s) => s.n);
  const missing = proposal.checklist.filter((c) => !c.mentioned).map((c) => c.item);
  return (
    <div className="proposal__result">
      <h4 className="proposal__title">Claude&apos;s proposal</h4>
      <p className="field__help">
        From {proposal.documents.map((d) => d.filename).join(", ")} · {formatDateTime(proposal.created_at)} ·{" "}
        {proposal.instructions}. Every step below quotes the documents. Nothing is added until you choose.
        {proposal.left_out > 0 &&
          ` ${proposal.left_out} more ${proposal.left_out === 1 ? "step was" : "steps were"} left out because ${proposal.left_out === 1 ? "it" : "they"} failed the checks.`}
      </p>
      {proposal.steps.length === 0 ? (
        <p className="field__help">Claude proposed no step that could be checked against the documents.</p>
      ) : (
        <ol className="proposal__steps" aria-label="Proposed steps">
          {proposal.steps.map((s) => (
            <li key={s.n} className="proposal__step">
              {used.has(s.n) ? (
                <p className="proposal__name">
                  {s.n}. {s.name} <span className="spine__meta">· added</span>
                </p>
              ) : (
                <CheckboxField
                  label={`${s.n}. ${s.name} · ${kindWord(s.kind)}${s.milestone ? ` · milestone ${s.milestone}` : ""}`}
                  checked={ticked.has(s.n)}
                  onChange={(on) =>
                    setTicked((current) => {
                      const next = new Set(current);
                      if (on) next.add(s.n);
                      else next.delete(s.n);
                      return next;
                    })
                  }
                />
              )}
              <ul className="proposal__quotes">
                {s.evidence.map((e) => (
                  <li key={e.segment_id}>
                    <span className="mono">
                      {e.filename} · {e.anchor}
                    </span>
                    : &ldquo;{e.quote}&rdquo;
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ol>
      )}
      {proposal.checklist.length > 0 && (
        <div className="proposal__checklist">
          <p className="field__help">
            Mentioned:{" "}
            {proposal.checklist.filter((c) => c.mentioned).map((c) => c.item).join(", ") || "none of the milestones"}.
          </p>
          {missing.length > 0 && (
            <p className="field__help">
              Not mentioned in these documents: {missing.join(", ")}. Add a step yourself if the stage has one.
            </p>
          )}
        </div>
      )}
      {add.error && (
        <p className="field__error" role="alert">
          {messageOf(add.error)}
        </p>
      )}
      {chosen.length > room && (
        <p className="field__help">
          The stage has room for {room} more {room === 1 ? "step" : "steps"}. Untick some, or fold them into a
          step&apos;s checks.
        </p>
      )}
      {chosen.length > 0 && chosen.length <= room && (
        <div className="spine__actions">
          <Button variant="primary" onClick={() => !add.isPending && add.mutate(chosen)}>
            {add.isPending ? "Adding…" : `Add the ${chosen.length} ticked ${chosen.length === 1 ? "step" : "steps"}`}
          </Button>
        </div>
      )}
    </div>
  );
}
