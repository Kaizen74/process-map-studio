# Change request for Org Modeling: job titles on role-family findings

**Status, 3 December 2026: OM1 is built** (Org Modeling 8862987, 2 December), checked by the cross-app scan (DECISIONS 130). OM2 is still open.

*From Process Map Studio, 1 December 2026 (its DECISIONS 116), updated 2 December 2026 (DECISIONS 129). Approved by Eric. Optional: Process Map Studio works without it. Paste into the Org Modeling build session.*

**Already built on the Process Map Studio side (R1d, its DECISIONS 121).** Setup → Role list → "Import role families from Org Modeling…" reads a unit's return file and makes each family a lane. It reads only: `format` = `compass-return`, `format_version` 1.x, `source_app` = `org-modeling`, the file's `country`, and each `role_family` finding's `ref` (`RF-nn`), `title` (the family name) and `metrics.headcount`. It also reads a `titles` list on each finding if present, and adds those titles to the lane's other names, so "OA (Acceptance)" in a document lands in the right lane. Today no `titles` arrive, so lanes match by family name only.

## Why

Process Map Studio is changing so that its swimlanes come from a list of roles rather than from phrases in the documents (a recent SOP draft had 27 lanes, such as "staff identifying the irregularity"). The best identity for a lane across units is Org Modeling's **role family** (`RF-nn`): it is defined once for the whole organisation, so it is the same in every unit.

Today a unit's return file sends one `role_family` finding per family, with:
- its name;
- `metrics.headcount`;
- `metrics.job_titles` (a count).

It does not send the job titles themselves. With them, Process Map Studio can read the same file Eric already downloads and match the titles it finds in documents and interviews (for example "OA (Acceptance)") to the right family.

## What was checked first

This request was written after reading Org Modeling at `main` (971db04, 26 November 2026):
- `API_CONTRACT.md`: Countries, Structure numbers;
- the `role_family` findings in the unit return files;
- `GET /structure/families`;
- `GET /compass/roles`, which matches Compass `RL-nnn` roles to job titles.

The Capability Compass keeps only the fields it knows from a return file, so an added field is ignored there and does no harm (`normaliseReturn` in the Compass's `app/js/compare.js`).

## OM1: job titles on each `role_family` finding (recommended)

1. In each **unit** return file (`GET /compass/return?link=<unit>`), each `role_family` finding gains `titles`: the job titles in that family held in that unit, sorted, each at most 80 characters (Process Map Studio drops a longer title). **Job titles only, never names.** An empty family is left out, as today.
2. Optional: `anchor_refs`, the Compass `RL-nnn` refs the family's titles were matched to (from the role matching on the Compass roles screen).
3. The whole-organisation file may carry the same fields, with all titles.
4. The readable `.txt` version may list the titles under each family.

**Acceptance tests:**
- The fictional Meridian unit file shows `titles` under each `RF-nn`.
- No person's name appears, checked by the existing anonymisation test.
- The Compass's sample import of the file still passes unchanged.
- `API_CONTRACT.md` records the field.

## OM2: cite Process Map Studio decision rights on a hypothesis (later, optional)

Let Eric attach a Process Map Studio `decision_right` finding (`S-nn`, with `on_paper`, `decided_by`, `accountable`) as evidence on an operating-model hypothesis `Hn`. This ties "who really decides" to the structure hypotheses. Nothing changes automatically.

**Acceptance test:** citing a fictional finding on H2 shows it on the hypothesis with its grade; removing it leaves the hypothesis unchanged.

## Not needed

- No new file format.
- No change to role families, metrics, the Compass hand-off or the existing return-file fields.

## Also (optional, 3 December 2026)

Refresh `backend/tests/fixtures/countries/arden_compass_handoff.json` and `belmar_compass_handoff.json` from the Capability Compass's `docs/samples/countries/`. The current samples carry `pilots[].stages` (CC1). Org Modeling already reads them correctly (checked by the cross-app run on 3 December); the refresh keeps that covered by its own tests. **Acceptance test:** the backend tests still pass.

