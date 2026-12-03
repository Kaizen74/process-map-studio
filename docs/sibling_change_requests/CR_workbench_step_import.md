# Change request for the AI Org Advisory Workbench: import Process Map Studio's steps

*From Process Map Studio, 1 December 2026 (its DECISIONS 116), updated 2 December 2026 (DECISIONS 129). Approved by Eric. Optional: without it, steps stay typed by hand as today. Paste into the Workbench build session.*

## Why

Process Map Studio now maps a value stream one **stage** at a time, on a common list of steps whose codes (`S-nn`) are the same in every unit. The Workbench already keeps processes with ordered steps and an optional Process Map Studio code on each step (`pms_step_id`, checked against `^S-\d{1,6}$`; D50). But the steps are typed by hand.

Process Map Studio already writes a step file for the Workbench (`workbench-steps.csv`), and nothing reads it yet. Importing it means tasks attach to exactly the steps on the map, with the same codes, in every unit.

## What was checked first

This request was written after reading the Workbench at `main` (0457b19, 12 November 2026):
- `backend/app/models/models.py`: `Process` with `value_stream`; `ProcessStep` with `seq`, `name`, `pms_step_id`; `TaskLink`;
- `backend/app/services/workflow_service.py`: `clean_pms_step_id`, `add_step`, `export_csv`;
- `backend/app/api/workflows.py`.

## The file (written by Process Map Studio)

The file is CSV, UTF-8 with a byte-order mark, one row per step on a published map. Columns, in order:

| Column | Meaning |
|---|---|
| Engagement key | The engagement key from the Capability Compass hand-off |
| Pilot | The value stream, `VS-nn` |
| Step code | `S-nn` |
| Step | The step's name |
| Kind | Activity, Decision or Approval |
| Lane role | Role name only, never a person |
| Compass role | `RL-nnn` or empty |
| Phase | Phase name |
| Work type | Clear, Complicated, Complex, Chaotic, or empty |
| Rule or judgment | `rule`, `judgment`, or empty |
| Work min | Number or empty |
| Wait min | Number or empty |
| System of record | System name, or "none: paper or memory" |
| Stage *(new)* | The stage name, for example "Accept & Secure" |
| Stage order *(new)* | The stage's position in the value stream |

The two new columns are added at the end, so the existing columns keep their positions. Process Map Studio records the final column list in its `API_CONTRACT.md`.

**Status on 3 December 2026:** the file has all 15 columns (Exports → "AI Org Advisory Workbench step file"; Process Map Studio DECISIONS 131). Stage and Stage order are filled for steps drafted on common steps and empty otherwise. Files exported before 3 December have only the first 13, so the import must also accept a file without them: then the stage is the **Phase** column (in a map built on common steps, each phase is a stage), and the stage order is the order in which each phase first appears in the file.

## W1: import the step file (recommended)

1. **Where.** On a workflow, "Import steps from Process Map Studio" takes the file.
2. **One process per stage.** The Workbench creates or finds the process named `<Pilot> <Stage>`, with `value_stream` = the Pilot column (`VS-nn`), and its steps in file order, with `pms_step_id` = the Step code (`S-nn`).
3. **Importing again** updates step names, adds new codes at their position, and leaves steps that are no longer in the file in place, marked "not in the latest map". Steps are matched by `S-nn`. Tasks already mapped to a step stay mapped.
4. **Checks.** A row whose code doesn't match `^S-\d{1,6}$` is reported and skipped. A file from a different engagement key is flagged, not blocked.
5. **What is shown.** The lane, kind and "rule or judgment" are shown on the step. They are reference only and never change task scoring.

**Acceptance tests:**
- A fictional three-stage file creates three processes with ordered, coded steps.
- A second import changes nothing.
- Renaming a step in the file renames it in the Workbench and keeps its tasks.
- A malformed code is reported.
- A file without the Stage and Stage order columns imports, with stages taken from Phase in order of first appearance.
- The PAX baseline is unchanged.

## W2: flag judgment steps placed in an automation zone (recommended)

When a task mapped to a step marked **Judgment** (or work type **Complex** or **Chaotic**) sits in an automation zone, show a flag: "This step is a judgment step in Process Map Studio: consider augmentation, not automation." It is a flag, never a block; the Workbench keeps its own scoring.

**Acceptance test:** a fictional judgment step with an automation-zone task shows the flag and its reason; a rule-based step shows none.

## Not needed

- No change to tasks, scoring, the Compass import or the Workbench's return file.
