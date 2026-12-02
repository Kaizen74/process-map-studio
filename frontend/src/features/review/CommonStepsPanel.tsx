import { useState } from "react";
import { Button, ErrorState, SelectField, TextField } from "../../components/common";
import { useCommonSteps, useDecideCandidate } from "../../hooks/useCommonSteps";
import { copyDetailsOf, messageOf } from "../../lib/errors";
import { coverageLine, type Candidate, type CandidateChoice, type MapStage } from "../../lib/commonSteps";
import { SPINE_KINDS } from "../../lib/spine";

/**
 * The common steps of a draft (PRD §3.21, R2b; DECISIONS 124): shown only for a draft made on
 * locked common steps. Which are on the map, which have no evidence yet, and the facts that fit
 * no common step, for Eric to make a new common step, detail of a step, or out of scope.
 */
export function CommonStepsPanel({
  versionId,
  engagementId,
  editable,
  onSelect,
}: {
  versionId: string;
  engagementId: string;
  editable: boolean;
  onSelect: (elementId: string) => void;
}) {
  const view = useCommonSteps(versionId);
  if (view.isError) {
    return (
      <ErrorState
        title="The common steps couldn't be loaded"
        message={messageOf(view.error)}
        details={copyDetailsOf(view.error)}
        onRetry={() => void view.refetch()}
      />
    );
  }
  if (!view.data || !view.data.spine_mode) return null;
  const missing = view.data.stages.flatMap((stage) =>
    stage.steps.filter((s) => !s.on_map).map((s) => ({ ...s, stage: stage.name })),
  );
  const open = view.data.candidates.filter((c) => c.status === "open");
  const decided = view.data.candidates.filter((c) => c.status !== "open");
  return (
    <section className="common-steps" aria-labelledby="common-steps-title">
      <h2 id="common-steps-title" className="common-steps__title">
        Common steps
      </h2>
      <p className="common-steps__line">{coverageLine(view.data)}</p>
      {missing.length > 0 && (
        <div>
          <h3 className="common-steps__subtitle">No evidence yet</h3>
          <ul className="common-steps__list" aria-label="Common steps with no evidence yet">
            {missing.map((s) => (
              <li key={s.id}>
                <span className="mono">{s.code}</span> {s.name} ({s.stage}): no passage read describes it yet. It is
                drawn once a source does.
              </li>
            ))}
          </ul>
        </div>
      )}
      {open.length > 0 && (
        <div>
          <h3 className="common-steps__subtitle">Facts that fit no common step</h3>
          <ul className="common-steps__list" aria-label="Facts that fit no common step">
            {open.map((c) => (
              <CandidateRow
                key={c.id}
                candidate={c}
                stages={view.data.stages}
                versionId={versionId}
                engagementId={engagementId}
                editable={editable}
                onSelect={onSelect}
              />
            ))}
          </ul>
        </div>
      )}
      {decided.length > 0 && (
        <p className="field__help">
          Decided: {decided.map((c) => c.resolution).join(" ")}
        </p>
      )}
    </section>
  );
}

function CandidateRow({
  candidate,
  stages,
  versionId,
  engagementId,
  editable,
  onSelect,
}: {
  candidate: Candidate;
  stages: MapStage[];
  versionId: string;
  engagementId: string;
  editable: boolean;
  onSelect: (elementId: string) => void;
}) {
  const decide = useDecideCandidate(versionId, engagementId);
  const [action, setAction] = useState("");
  const [stageId, setStageId] = useState(stages[0]?.id ?? "");
  const [name, setName] = useState("");
  const [kind, setKind] = useState("activity");
  const [elementId, setElementId] = useState("");
  const onMap = stages.flatMap((s) => s.steps.filter((x) => x.on_map && x.element_id));
  const where = [candidate.source, candidate.section].filter(Boolean).join(" · ");

  let choice: CandidateChoice | null = null;
  let missing = "";
  if (action === "new_step") {
    if (name.trim()) choice = { action: "new_step", stage_id: stageId, name: name.trim(), kind };
    else missing = "Type the new common step's name.";
  } else if (action === "detail") {
    if (elementId) choice = { action: "detail", element_id: elementId };
    else missing = "Choose the step these facts are detail of.";
  } else if (action === "out") {
    choice = { action: "out" };
  }

  return (
    <li className="common-steps__candidate">
      <p className="common-steps__where">{where || "A source"}</p>
      <ul className="common-steps__facts">
        {candidate.claims.map((c) => (
          <li key={c.id}>
            {c.text} <span className="common-steps__quote">&ldquo;{c.quote}&rdquo;</span>
          </li>
        ))}
      </ul>
      {editable && (
        <form
          className="common-steps__form"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            if (choice && !decide.isPending) decide.mutate({ id: candidate.id, choice });
          }}
        >
          <SelectField
            label="What are these facts?"
            value={action}
            onChange={setAction}
            options={[
              { value: "", label: "Choose…" },
              { value: "new_step", label: "A new common step" },
              { value: "detail", label: "Detail of a step on the map" },
              { value: "out", label: "Out of scope" },
            ]}
          />
          {action === "new_step" && (
            <>
              <SelectField
                label="Stage"
                value={stageId}
                onChange={setStageId}
                options={stages.map((s) => ({ value: s.id, label: s.name }))}
              />
              <TextField label="New common step" value={name} onChange={setName} />
              <SelectField label="Kind" value={kind} onChange={setKind} options={SPINE_KINDS} />
            </>
          )}
          {action === "detail" && (
            <SelectField
              label="Step"
              value={elementId}
              onChange={setElementId}
              options={[
                { value: "", label: "Choose a step" },
                ...onMap.map((s) => ({ value: s.element_id ?? "", label: `${s.code ?? ""} ${s.name}`.trim() })),
              ]}
            />
          )}
          {missing && <p className="field__help">{missing}</p>}
          {decide.error && (
            <p className="field__error" role="alert">
              {messageOf(decide.error)}
            </p>
          )}
          <div className="common-steps__actions">
            {choice && (
              <Button type="submit" variant="primary">
                {decide.isPending ? "Saving…" : "Save"}
              </Button>
            )}
            {action === "detail" && elementId && (
              <Button variant="link" onClick={() => onSelect(elementId)}>
                Show that step
              </Button>
            )}
          </div>
        </form>
      )}
    </li>
  );
}
