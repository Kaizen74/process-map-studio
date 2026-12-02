import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import type { Engagement } from "../../api/types";
import {
  Button,
  Card,
  CheckboxField,
  Dialog,
  TextField,
} from "../../components/common";
import { useToast } from "../../components/shell";
import { useAnotherCountry } from "../../hooks/useEngagements";
import { useRoles } from "../../hooks/useRoles";
import { useSpine } from "../../hooks/useSpine";
import { useVersions } from "../../hooks/useVersions";
import { engagementPath } from "../../lib/engagementSteps";
import { fieldOf, messageOf } from "../../lib/errors";

/**
 * Map this process in another unit (2026-11-13, DECISIONS 98): a new engagement for another
 * country, started from this one's scope card, conventions and the lane names Eric leaves ticked.
 * Unlike Map another flow, no document, map, code or name to hide comes along: another unit
 * has its own sources. Offered once this engagement has a published version, or a stage whose
 * common steps are locked (R1a, DECISIONS 118): the stages and common steps come along with
 * their codes, so the two units are mapped on the same steps.
 */
export function AnotherCountryCard({ engagement }: { engagement: Engagement }) {
  const start = useAnotherCountry(engagement.id);
  const roles = useRoles(engagement.id).data ?? [];
  const versions = useVersions(engagement.id).data ?? [];
  const published = versions.some(
    (v) => v.state === "published" || v.state === "superseded",
  );
  const lockedStages = (useSpine(engagement.id).data?.stages ?? []).filter((s) => s.locked_at);
  const ready = published || lockedStages.length > 0;
  const navigate = useNavigate();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [country, setCountry] = useState("");
  const [name, setName] = useState("");
  const [errors, setErrors] = useState<{ country?: string; name?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [leftBehind, setLeftBehind] = useState<ReadonlySet<string>>(new Set());
  const kept = roles.filter((r) => !leftBehind.has(r.id));

  function tick(roleId: string, bring: boolean) {
    setLeftBehind((current) => {
      const next = new Set(current);
      if (bring) next.delete(roleId);
      else next.add(roleId);
      return next;
    });
  }

  function close() {
    setOpen(false);
    setCountry("");
    setName("");
    setErrors({});
    setFormError(null);
    setLeftBehind(new Set());
  }

  function onSubmit(event?: FormEvent) {
    event?.preventDefault();
    if (!country.trim()) {
      setErrors({ country: "Type the unit this map will cover (a country, station, asset or business unit)." });
      return;
    }
    if (start.isPending) return;
    const body = {
      country: country.trim(),
      ...(name.trim() ? { name: name.trim() } : {}),
      ...(leftBehind.size > 0 ? { role_ids: kept.map((r) => r.id) } : {}),
    };
    start.mutate(body, {
      onSuccess: (made) => {
        close();
        toast(
          `Started ${made.name} with this scope card, conventions and lanes. Add its own sources, then draft it.`,
        );
        void navigate(`/engagements/${encodeURIComponent(made.id)}/setup`);
      },
      onError: (e) => {
        const field = fieldOf(e);
        if (field === "country" || field === "name")
          setErrors({ [field]: messageOf(e) });
        else setFormError(messageOf(e));
      },
    });
  }

  const process = engagement.process_name || engagement.name;
  return (
    <Card
      title="The same process in another unit"
      description="Map this process in another unit to compare the two maps later. The new engagement starts with this scope card, conventions and lanes, and its own sources: no document, map or name crosses."
    >
      {ready ? (
        <div>
          <Button onClick={() => setOpen(true)}>
            Map this process in another unit…
          </Button>
        </div>
      ) : (
        <p className="field__help">
          Publish a version of this map, or lock a stage&apos;s common steps,
          first: another unit starts from a published map or from agreed
          common steps.
        </p>
      )}
      <p className="field__help">
        Once both units have a published map, compare them on{" "}
        <Link to={engagementPath(engagement.id, "compare")}>Compare units</Link>.
      </p>
      <Dialog
        open={open}
        title="Map this process in another unit"
        description={`A new engagement for ${process} in another unit. ${engagement.name} stays as it is.`}
        onClose={close}
        actions={
          <>
            <Button onClick={close}>Cancel</Button>
            <Button variant="primary" onClick={() => onSubmit()}>
              {start.isPending ? "Starting…" : "Start this unit"}
            </Button>
          </>
        }
      >
        <form className="setup-form" onSubmit={onSubmit} noValidate>
          <TextField
            label="Unit"
            value={country}
            onChange={(v) => {
              setCountry(v);
              setErrors({});
            }}
            error={errors.country ?? null}
            help={
              engagement.country
                ? `This map covers ${engagement.country}.`
                : "For example Belmar."
            }
          />
          <TextField
            label="Engagement name (optional)"
            value={name}
            onChange={setName}
            error={errors.name ?? null}
            help={`Left empty: ${process} — ${country.trim() || "the country"}.`}
          />
          {lockedStages.length > 0 && (
            <p className="field__help">
              The stages and common steps come along with their codes:{" "}
              {lockedStages.map((s) => s.name).join(", ")}.
            </p>
          )}
          {roles.length > 0 && (
            <fieldset className="role-picks">
              <legend>Lanes to bring along</legend>
              <p className="field__help">
                Lane names only. Untick the roles this unit doesn't have.
              </p>
              {roles.map((r) => (
                <CheckboxField
                  key={r.id}
                  label={r.name}
                  checked={!leftBehind.has(r.id)}
                  onChange={(c) => tick(r.id, c)}
                />
              ))}
            </fieldset>
          )}
          {formError && (
            <p className="field__error" role="alert">
              {formError}
            </p>
          )}
        </form>
      </Dialog>
    </Card>
  );
}
