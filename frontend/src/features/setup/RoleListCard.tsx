import { useRef, useState } from "react";
import type { Role } from "../../api/types";
import { Button, Card, CheckboxField, Dialog, ErrorState, SelectField, Skeleton } from "../../components/common";
import { useToast } from "../../components/shell";
import { useImportFamilies, useMapRolePhrase, usePreviewFamilies, useRoleList, useSetLanesFromList } from "../../hooks/useRoleList";
import { copyDetailsOf, messageOf } from "../../lib/errors";
import { familyAction, importedLine, takenLine, type FamiliesPreview, type RolePhrase } from "../../lib/roleList";

const NOT_JSON = "That file isn't a JSON file. Download the unit's return file from Org Modeling and choose it here.";

/**
 * A role list per unit (PRD §3.21, R1d; DECISIONS 121): lanes from the list only, the Org
 * Modeling role families as lanes, and each phrase a source uses for a role off the list,
 * mapped once to a lane.
 */
export function RoleListCard({ engagementId, roles }: { engagementId: string; roles: readonly Role[] }) {
  const list = useRoleList(engagementId);
  const setLanes = useSetLanesFromList(engagementId);
  const open = (list.data?.phrases ?? []).filter((p) => p.status === "open");
  const mapped = (list.data?.phrases ?? []).filter((p) => p.status === "mapped");
  return (
    <Card
      title="Role list"
      description="Lanes come from this unit's role list, not from the words a document happens to use. Link each lane to its Org Modeling role family (RF-nn) so the same code is the same lane in every unit."
    >
      {list.isError ? (
        <ErrorState
          title="The role list couldn't be loaded"
          message={messageOf(list.error)}
          details={copyDetailsOf(list.error)}
          onRetry={() => void list.refetch()}
        />
      ) : !list.data ? (
        <div className="stack" aria-busy="true">
          <Skeleton height="24px" />
          <Skeleton height="24px" width="70%" />
        </div>
      ) : (
        <div className="unit-roles">
          <CheckboxField
            label="Lanes from this list only"
            checked={list.data.lanes_from_list}
            onChange={(on) => setLanes.mutate(on)}
            help={
              list.data.lanes_from_list
                ? "A draft never adds a lane. A step whose role isn't on the list waits under To place, and the words used are listed below to map once."
                : "Off: a draft may add a lane for a role it finds in the sources."
            }
            error={setLanes.error ? messageOf(setLanes.error) : null}
          />
          <p className="field__help">
            {list.data.families_linked === 0
              ? "No lane is linked to a role family yet."
              : `${list.data.families_linked} ${list.data.families_linked === 1 ? "lane is" : "lanes are"} linked to a role family.`}
          </p>
          <ImportFamilies engagementId={engagementId} />
          {open.length > 0 && (
            <section aria-labelledby="phrases-title" className="unit-roles__phrases">
              <h3 id="phrases-title" className="unit-roles__title">
                Words to map to a lane
              </h3>
              <p className="field__help">
                The sources call a role by these words, which aren&apos;t on the list. Map each once: it becomes the lane&apos;s
                other name, and the steps waiting for it move into the lane.
              </p>
              <ul className="unit-roles__items">
                {open.map((p) => (
                  <PhraseRow key={p.id} engagementId={engagementId} phrase={p} roles={roles} />
                ))}
              </ul>
            </section>
          )}
          {mapped.length > 0 && (
            <p className="field__help">
              Mapped:{" "}
              {mapped
                .map((p) => `"${p.phrase}" to ${roles.find((r) => r.id === p.role_id)?.name ?? "a removed lane"}`)
                .join(" · ")}
              .
            </p>
          )}
        </div>
      )}
    </Card>
  );
}

function PhraseRow({ engagementId, phrase, roles }: { engagementId: string; phrase: RolePhrase; roles: readonly Role[] }) {
  const map = useMapRolePhrase(engagementId);
  const toast = useToast();
  const [roleId, setRoleId] = useState("");
  return (
    <li className="unit-roles__item">
      <span className="unit-roles__phrase">
        &ldquo;{phrase.phrase}&rdquo;
        <span className="spine__meta">
          {" "}
          · {phrase.waiting === 1 ? "1 step waiting" : `${phrase.waiting} steps waiting`}
        </span>
      </span>
      <SelectField
        label={`Lane for "${phrase.phrase}"`}
        value={roleId}
        options={[{ value: "", label: "Choose a lane" }, ...roles.map((r) => ({ value: r.id, label: r.name }))]}
        onChange={setRoleId}
      />
      <span className="spine__actions">
        {roleId ? (
          <Button
            variant="primary"
            onClick={() =>
              map.mutate(
                { id: phrase.id, roleId },
                {
                  onSuccess: (list) =>
                    toast(
                      `Mapped. ${list.placed ? `${list.placed} ${list.placed === 1 ? "step" : "steps"} moved into the lane.` : "Later drafts use it."}`,
                    ),
                },
              )
            }
          >
            Map
          </Button>
        ) : (
          <span className="field__help">Choose a lane to map it.</span>
        )}
        <Button variant="link" onClick={() => map.mutate({ id: phrase.id, roleId: null, dismiss: true })}>
          Not a role: dismiss
        </Button>
      </span>
      {map.error && (
        <p className="field__error" role="alert">
          {messageOf(map.error)}
        </p>
      )}
    </li>
  );
}

function ImportFamilies({ engagementId }: { engagementId: string }) {
  const input = useRef<HTMLInputElement>(null);
  const preview = usePreviewFamilies(engagementId);
  const apply = useImportFamilies(engagementId);
  const toast = useToast();
  const [file, setFile] = useState<unknown>(null);
  const [found, setFound] = useState<FamiliesPreview | null>(null);
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set());
  const [error, setError] = useState<string | null>(null);

  function close() {
    setFound(null);
    setFile(null);
    apply.reset();
  }

  async function read(picked: File) {
    setError(null);
    let parsed: unknown;
    try {
      parsed = JSON.parse(await picked.text());
    } catch {
      setError(NOT_JSON);
      return;
    }
    preview.mutate(parsed, {
      onSuccess: (result) => {
        setFile(parsed);
        setFound(result);
        setChosen(new Set(result.families.filter((f) => f.headcount > 0).map((f) => f.ref)));
      },
      onError: (e) => setError(messageOf(e)),
    });
  }

  const refs = (found?.families ?? []).filter((f) => chosen.has(f.ref)).map((f) => f.ref);
  return (
    <div className="unit-roles__import">
      <Button onClick={() => input.current?.click()}>
        {preview.isPending ? "Reading the file…" : "Import role families from Org Modeling…"}
      </Button>
      <input
        ref={input}
        type="file"
        accept=".json,application/json"
        className="visually-hidden"
        tabIndex={-1}
        aria-hidden="true"
        data-testid="families-file-input"
        onChange={(event) => {
          const picked = event.target.files?.[0];
          event.target.value = "";
          if (picked) void read(picked);
        }}
      />
      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}
      <Dialog
        open={found !== null}
        title="Import role families"
        description={`From the Org Modeling return file${found?.country ? ` for ${found.country}` : ""}. Tick the families this unit's lanes are. Only their names, codes and job titles come in.`}
        onClose={close}
        actions={
          <>
            <Button onClick={close}>Cancel</Button>
            {refs.length > 0 ? (
              <Button
                variant="primary"
                onClick={() =>
                  apply.mutate(
                    { file, refs },
                    {
                      onSuccess: (done) => {
                        close();
                        toast(importedLine(done));
                      },
                    },
                  )
                }
              >
                {apply.isPending ? "Importing…" : `Import ${refs.length} ${refs.length === 1 ? "family" : "families"}`}
              </Button>
            ) : null}
          </>
        }
      >
        <fieldset className="unit-roles__families">
          <legend>Role families</legend>
          {(found?.families ?? []).map((f) => (
            <CheckboxField
              key={f.ref}
              label={`${f.ref} · ${f.name} · ${f.headcount === 1 ? "1 person" : `${f.headcount} people`} · ${familyAction(f)}`}
              checked={chosen.has(f.ref)}
              onChange={(on) =>
                setChosen((current) => {
                  const next = new Set(current);
                  if (on) next.add(f.ref);
                  else next.delete(f.ref);
                  return next;
                })
              }
              help={
                [
                  f.titles.length > 0 ? `Job titles: ${f.titles.join(", ")}` : "",
                  f.taken && f.taken.length > 0 ? takenLine(f.taken) : "",
                ]
                  .filter(Boolean)
                  .join(" ") || undefined
              }
            />
          ))}
        </fieldset>
        {refs.length === 0 && <p className="field__help">Tick at least one family to import.</p>}
        {apply.error && (
          <p className="field__error" role="alert">
            {messageOf(apply.error)}
          </p>
        )}
      </Dialog>
    </div>
  );
}
