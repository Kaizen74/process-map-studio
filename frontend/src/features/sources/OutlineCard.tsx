import { useMemo, useState } from "react";
import { useParams } from "react-router";
import { Button, Card, Chip, ErrorState, Skeleton } from "../../components/common";
import { useOutline, useSaveOutline } from "../../hooks/useOutline";
import { useSpine } from "../../hooks/useSpine";
import { copyDetailsOf, messageOf } from "../../lib/errors";
import { plural } from "../../lib/format";
import {
  SECTION_USES,
  pagesText,
  readingLine,
  sectionUseWord,
  type OutlineSection,
  type SectionUse,
} from "../../lib/outline";

const KIND_WORD: Record<OutlineSection["kind"], string> = {
  front: "Front matter",
  section: "Section",
  appendix: "Appendix",
};

/**
 * What to read in a document (PRD §3.21, R1b; DECISIONS 119): the document's sections, each
 * marked Read, Reference only or Leave out. A draft reads only the sections marked Read; until
 * Eric saves a choice, the whole document is read. Nothing here calls Claude.
 */
export function OutlineCard({ sourceId, filename }: { sourceId: string; filename: string }) {
  const { engagementId = "" } = useParams();
  const outline = useOutline(sourceId);
  const save = useSaveOutline(sourceId);
  const stages = useSpine(engagementId).data?.stages ?? [];
  const [uses, setUses] = useState<Record<string, SectionUse>>({});
  const [stageOf, setStageOf] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState<string | null>(null);

  const sections = useMemo(() => outline.data?.sections ?? [], [outline.data]);
  const choiceOf = (s: OutlineSection) => uses[s.key] ?? s.use;
  const stageFor = (s: OutlineSection) => stageOf[s.key] ?? s.stage_id ?? "";
  const changed = sections.some((s) => choiceOf(s) !== s.use || stageFor(s) !== (s.stage_id ?? ""));
  const nothingRead = sections.length > 0 && sections.every((s) => choiceOf(s) !== "include");

  function reset() {
    setUses({});
    setStageOf({});
  }

  function choose(key: string, use: SectionUse) {
    setSaved(null);
    setUses((current) => ({ ...current, [key]: use }));
  }

  function suggest() {
    setSaved(null);
    setUses(Object.fromEntries(sections.map((s) => [s.key, s.suggested])));
  }

  function submit() {
    if (save.isPending || nothingRead) return;
    const body = sections.map((s) => {
      const use = choiceOf(s);
      const stage = stageFor(s);
      return { key: s.key, use, ...(use === "include" && stage ? { stage_id: stage } : {}) };
    });
    save.mutate(body, {
      onSuccess: () => {
        reset();
        setSaved("Saved. The next draft reads only the sections marked Read.");
      },
    });
  }

  function readWhole() {
    if (save.isPending) return;
    save.mutate([], {
      onSuccess: () => {
        reset();
        setSaved("Saved. The next draft reads the whole document.");
      },
    });
  }

  return (
    <Card
      title="What to read in this document"
      description={`Mark the sections of ${filename} that describe the work. A draft reads only the sections marked Read, which keeps it focused and cheaper. Lists and tables such as permit codes or charges can stay as Reference only.`}
    >
      {outline.isError ? (
        <ErrorState
          title="The sections couldn't be shown"
          message={messageOf(outline.error)}
          details={copyDetailsOf(outline.error)}
          onRetry={() => void outline.refetch()}
        />
      ) : !outline.data ? (
        <div className="stack" aria-busy="true">
          <Skeleton height="24px" />
          <Skeleton height="24px" width="80%" />
        </div>
      ) : sections.length === 0 ? (
        <p className="field__help">This file has no passages yet, so there is nothing to choose.</p>
      ) : (
        <div className="outline">
          <p className="outline__summary" aria-live="polite">
            {outline.data.chosen || changed
              ? readingLine(sections, uses)
              : `Not chosen yet: the whole document is read (${plural(sections.length, "section")}).`}
            {changed && " · not saved yet"}
          </p>
          <ol className="outline__list" aria-label={`Sections of ${filename}`}>
            {sections.map((s) => {
              const use = choiceOf(s);
              return (
                <li key={s.key} className={["outline__row", use !== "include" ? "outline__row--skipped" : ""].join(" ")}>
                  <div className="outline__title">
                    <span className="outline__name">{s.title}</span>
                    <span className="outline__meta">
                      {KIND_WORD[s.kind]} · {pagesText(s)} · {plural(s.passages, "passage")}
                      {s.suggested !== use && ` · suggested: ${sectionUseWord(s.suggested)}`}
                    </span>
                    {s.flowchart && (
                      <span className="outline__tags">
                        <Chip>Flowchart</Chip>
                      </span>
                    )}
                  </div>
                  <select
                    className="field__control outline__choice"
                    aria-label={`What to do with ${s.title}`}
                    value={use}
                    onChange={(event) => choose(s.key, event.target.value as SectionUse)}
                  >
                    {SECTION_USES.map((u) => (
                      <option key={u.value} value={u.value}>
                        {u.label}
                      </option>
                    ))}
                  </select>
                  {stages.length > 0 && use === "include" && (
                    <select
                      className="field__control outline__choice"
                      aria-label={`Stage of ${s.title}`}
                      value={stageFor(s)}
                      onChange={(event) => {
                        setSaved(null);
                        setStageOf((current) => ({ ...current, [s.key]: event.target.value }));
                      }}
                    >
                      <option value="">No stage</option>
                      {stages.map((stage) => (
                        <option key={stage.id} value={stage.id}>
                          {stage.name}
                        </option>
                      ))}
                    </select>
                  )}
                </li>
              );
            })}
          </ol>
          {nothingRead && (
            <p className="field__error" role="alert">
              Mark at least one section Read, or use Read the whole document.
            </p>
          )}
          {save.error && (
            <p className="field__error" role="alert">
              {messageOf(save.error)}
            </p>
          )}
          {saved && !changed && (
            <p className="field__help" role="status">
              {saved}
            </p>
          )}
          <div className="outline__actions">
            {!nothingRead && (
              <Button variant="primary" onClick={submit}>
                {save.isPending ? "Saving…" : "Save what to read"}
              </Button>
            )}
            <Button onClick={suggest}>Use the suggestions</Button>
            {changed && <Button onClick={reset}>Undo changes</Button>}
            {outline.data.chosen && <Button onClick={readWhole}>Read the whole document</Button>}
          </div>
        </div>
      )}
    </Card>
  );
}
