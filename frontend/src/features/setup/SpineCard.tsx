import { useState, type FormEvent } from "react";
import type { Engagement } from "../../api/types";
import {
  Button,
  Card,
  CheckboxField,
  Dialog,
  ErrorState,
  SelectField,
  Skeleton,
  TextField,
} from "../../components/common";
import {
  useAddSpineStep,
  useAddStage,
  useEditSpineStep,
  useEditStage,
  useLockStage,
  useRemoveSpineStep,
  useRemoveStage,
  useSpine,
} from "../../hooks/useSpine";
import { copyDetailsOf, messageOf } from "../../lib/errors";
import { formatDate } from "../../lib/format";
import { ProposalPanel } from "./ProposalPanel";
import {
  SPINE_KINDS,
  codesNote,
  kindWord,
  lockSentence,
  type SpineKind,
  type SpineStep,
  type Stage,
} from "../../lib/spine";

/**
 * Stages and common steps (PRD §3.21, R1a; DECISIONS 116, 118): the value stream's stages and,
 * for each, the common step list every unit is mapped on. Locking a stage gives its steps their
 * codes; after that, steps are only renamed or added, never removed or recoded.
 */
export function SpineCard({ engagement }: { engagement: Engagement }) {
  const spine = useSpine(engagement.id);
  const unit = engagement.country || engagement.name;
  return (
    <Card
      title="Stages and common steps"
      description="The stages of this value stream, and each stage's common steps: the same list in every unit, so units can be compared step by step. Lock a stage once its steps are agreed: locking gives each step its code (S-nn)."
    >
      {spine.isError ? (
        <ErrorState
          title="The stages couldn't be loaded"
          message={messageOf(spine.error)}
          details={copyDetailsOf(spine.error)}
          onRetry={() => void spine.refetch()}
        />
      ) : !spine.data ? (
        <div className="stack" aria-busy="true">
          <Skeleton height="28px" />
          <Skeleton height="28px" width="70%" />
        </div>
      ) : (
        <div className="spine">
          {codesNote(spine.data.codes_from) && (
            <p className="field__help" role="note">
              {codesNote(spine.data.codes_from)}
            </p>
          )}
          {spine.data.stages.length === 0 && (
            <p className="field__help">No stage yet. Add the first stage of this value stream, for example Accept & Secure.</p>
          )}
          {spine.data.stages.map((stage, index) => (
            <StageBlock
              key={stage.id}
              engagementId={engagement.id}
              stage={stage}
              first={index === 0}
              last={index === spine.data.stages.length - 1}
              maxSteps={spine.data.max_steps}
              codesFrom={spine.data.codes_from}
              unit={unit}
            />
          ))}
          <AddStage engagementId={engagement.id} />
        </div>
      )}
    </Card>
  );
}

function AddStage({ engagementId }: { engagementId: string }) {
  const add = useAddStage(engagementId);
  const [name, setName] = useState("");
  function submit(event: FormEvent) {
    event.preventDefault();
    if (add.isPending) return;
    add.mutate({ name }, { onSuccess: () => setName("") });
  }
  return (
    <form className="spine__add" onSubmit={submit} noValidate>
      <TextField
        label="New stage"
        value={name}
        onChange={setName}
        placeholder="For example Build & Load"
        error={add.error ? messageOf(add.error) : null}
      />
      <Button type="submit">{add.isPending ? "Adding…" : "Add stage"}</Button>
    </form>
  );
}

function StageBlock({
  engagementId,
  stage,
  first,
  last,
  maxSteps,
  codesFrom,
  unit,
}: {
  engagementId: string;
  stage: Stage;
  first: boolean;
  last: boolean;
  maxSteps: number;
  codesFrom: number;
  unit: string;
}) {
  const edit = useEditStage(engagementId);
  const remove = useRemoveStage(engagementId);
  const lock = useLockStage(engagementId);
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState<"lock" | "remove" | null>(null);
  const [proposing, setProposing] = useState(false);
  const locked = Boolean(stage.locked_at);
  const problem = edit.error ?? remove.error ?? lock.error;
  return (
    <section className="spine__stage" aria-labelledby={`stage-${stage.id}`}>
      <div className="spine__head">
        <h3 id={`stage-${stage.id}`} className="spine__name">
          {stage.order}. {stage.name}
        </h3>
        {stage.compass_ref && (
          <span className="spine__status">
            From the Capability Compass · <span className="mono">{stage.compass_ref}</span>
          </span>
        )}
        <span className="spine__status">
          {locked
            ? `Locked on ${formatDate(stage.locked_at ?? "")}`
            : `Not locked yet · ${stage.steps.length} of ${maxSteps} steps`}
        </span>
      </div>
      {(stage.starts_when || stage.ends_when) && !editing && (
        <p className="field__help">
          {stage.starts_when && `Starts when: ${stage.starts_when}. `}
          {stage.ends_when && `Ends when: ${stage.ends_when}.`}
        </p>
      )}
      {editing ? (
        <StageForm
          stage={stage}
          busy={edit.isPending}
          onCancel={() => setEditing(false)}
          onSave={(body) => edit.mutate({ id: stage.id, body }, { onSuccess: () => setEditing(false) })}
        />
      ) : (
        <div className="spine__actions">
          <Button onClick={() => setEditing(true)}>Edit stage</Button>
          {!first && (
            <Button onClick={() => edit.mutate({ id: stage.id, body: { order: stage.order - 1 } })}>Move up</Button>
          )}
          {!last && (
            <Button onClick={() => edit.mutate({ id: stage.id, body: { order: stage.order + 1 } })}>Move down</Button>
          )}
          {!locked && <Button onClick={() => setConfirm("remove")}>Remove stage</Button>}
          {!locked && !proposing && (
            <Button onClick={() => setProposing(true)}>Ask Claude to propose steps…</Button>
          )}
          {!locked && stage.steps.length >= 2 && (
            <Button variant="primary" onClick={() => setConfirm("lock")}>
              Lock the common steps…
            </Button>
          )}
        </div>
      )}
      {!locked && stage.steps.length < 2 && (
        <p className="field__help">Add at least 2 steps to lock this stage and give its steps their codes.</p>
      )}
      {problem && (
        <p className="field__error" role="alert">
          {messageOf(problem)}
        </p>
      )}
      {proposing && !locked && (
        <ProposalPanel
          engagementId={engagementId}
          stage={stage}
          room={maxSteps - stage.steps.length}
          onClose={() => setProposing(false)}
        />
      )}
      <ol className="spine__steps" aria-label={`Common steps of ${stage.name}`}>
        {stage.steps.map((step, index) => (
          <StepRow
            key={step.id}
            engagementId={engagementId}
            step={step}
            locked={locked}
            first={index === 0}
            last={index === stage.steps.length - 1}
          />
        ))}
      </ol>
      {stage.steps.length < maxSteps ? (
        <AddStep engagementId={engagementId} stage={stage} unit={unit} />
      ) : (
        <p className="field__help">
          This stage holds the most steps a map can show ({maxSteps}). Fold the rest into a step&apos;s checks, or split
          the stage.
        </p>
      )}
      <Dialog
        open={confirm !== null}
        title={confirm === "lock" ? `Lock the common steps of ${stage.name}?` : `Remove ${stage.name}?`}
        description={
          confirm === "lock"
            ? lockSentence(stage, codesFrom)
            : `This removes the stage and its ${stage.steps.length} steps. They have no codes yet, so nothing else uses them.`
        }
        onClose={() => setConfirm(null)}
        actions={
          <>
            <Button onClick={() => setConfirm(null)}>Cancel</Button>
            <Button
              variant={confirm === "lock" ? "primary" : "danger"}
              onClick={() => {
                const done = { onSettled: () => setConfirm(null) };
                if (confirm === "lock") lock.mutate(stage.id, done);
                else remove.mutate(stage.id, done);
              }}
            >
              {confirm === "lock" ? "Lock and give codes" : "Remove stage"}
            </Button>
          </>
        }
      />
    </section>
  );
}

function StageForm({
  stage,
  busy,
  onSave,
  onCancel,
}: {
  stage: Stage;
  busy: boolean;
  onSave: (body: { name: string; starts_when: string; ends_when: string }) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(stage.name);
  const [starts, setStarts] = useState(stage.starts_when);
  const [ends, setEnds] = useState(stage.ends_when);
  return (
    <form
      className="spine__form"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (!busy) onSave({ name, starts_when: starts, ends_when: ends });
      }}
    >
      <TextField label="Stage name" value={name} onChange={setName} />
      <TextField label="Starts when" value={starts} onChange={setStarts} placeholder="For example Cargo arrives at the terminal" />
      <TextField label="Ends when" value={ends} onChange={setEnds} placeholder="For example Accepted, ready for carriage" />
      <div className="spine__actions">
        <Button type="submit" variant="primary">
          {busy ? "Saving…" : "Save stage"}
        </Button>
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

function StepRow({
  engagementId,
  step,
  locked,
  first,
  last,
}: {
  engagementId: string;
  step: SpineStep;
  locked: boolean;
  first: boolean;
  last: boolean;
}) {
  const edit = useEditSpineStep(engagementId);
  const remove = useRemoveSpineStep(engagementId);
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(step.name);
  const [kind, setKind] = useState(step.kind);
  const [milestone, setMilestone] = useState(step.milestone);
  const problem = edit.error ?? remove.error;
  if (editing) {
    return (
      <li className="spine__step spine__step--editing">
        <form
          className="spine__form"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            if (edit.isPending) return;
            const body = locked ? { name, milestone } : { name, milestone, kind: kind as SpineKind };
            edit.mutate({ id: step.id, body }, { onSuccess: () => setEditing(false) });
          }}
        >
          <TextField label="Step name" value={name} onChange={setName} />
          {!locked && <SelectField label="Kind" value={kind} options={SPINE_KINDS} onChange={setKind} />}
          <TextField
            label="Industry milestone (optional)"
            value={milestone}
            onChange={setMilestone}
            placeholder="For example RCS"
          />
          {problem && (
            <p className="field__error" role="alert">
              {messageOf(problem)}
            </p>
          )}
          <div className="spine__actions">
            <Button type="submit" variant="primary">
              {edit.isPending ? "Saving…" : "Save step"}
            </Button>
            <Button onClick={() => setEditing(false)}>Cancel</Button>
          </div>
        </form>
      </li>
    );
  }
  return (
    <li className="spine__step">
      <span className="spine__code mono">{step.code ?? "–"}</span>
      <span className="spine__label">
        {step.name}
        <span className="spine__meta">
          {" · "}
          {kindWord(step.kind)}
          {step.milestone && ` · milestone ${step.milestone}`}
          {step.local_to && ` · only in ${step.local_to}`}
        </span>
      </span>
      <span className="spine__step-actions">
        <Button
          variant="link"
          aria-label={`Edit ${step.name}`}
          onClick={() => {
            setName(step.name);
            setKind(step.kind);
            setMilestone(step.milestone);
            setEditing(true);
          }}
        >
          Edit
        </Button>
        {!locked && !first && (
          <Button
            variant="link"
            aria-label={`Move ${step.name} up`}
            onClick={() => edit.mutate({ id: step.id, body: { order: step.order - 1 } })}
          >
            Up
          </Button>
        )}
        {!locked && !last && (
          <Button
            variant="link"
            aria-label={`Move ${step.name} down`}
            onClick={() => edit.mutate({ id: step.id, body: { order: step.order + 1 } })}
          >
            Down
          </Button>
        )}
        {!locked && (
          <Button variant="link" aria-label={`Remove ${step.name}`} onClick={() => remove.mutate(step.id)}>
            Remove
          </Button>
        )}
      </span>
      {problem && (
        <p className="field__error spine__step-error" role="alert">
          {messageOf(problem)}
        </p>
      )}
    </li>
  );
}

function AddStep({ engagementId, stage, unit }: { engagementId: string; stage: Stage; unit: string }) {
  const add = useAddSpineStep(engagementId);
  const [name, setName] = useState("");
  const [kind, setKind] = useState<string>("activity");
  const [local, setLocal] = useState(false);
  const locked = Boolean(stage.locked_at);
  return (
    <form
      className="spine__add"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (add.isPending) return;
        add.mutate(
          { stageId: stage.id, body: { name, kind: kind as SpineKind, local: locked && local } },
          {
            onSuccess: () => {
              setName("");
              setLocal(false);
            },
          },
        );
      }}
    >
      <TextField
        label={`New step in ${stage.name}`}
        value={name}
        onChange={setName}
        error={add.error ? messageOf(add.error) : null}
      />
      <SelectField label="Kind" value={kind} options={SPINE_KINDS} onChange={setKind} />
      {locked && (
        <CheckboxField
          label={`Only in ${unit} (not a common step)`}
          checked={local}
          onChange={setLocal}
          help="A local step gets its own code and is shown in this unit only."
        />
      )}
      <Button type="submit">{add.isPending ? "Adding…" : "Add step"}</Button>
    </form>
  );
}
