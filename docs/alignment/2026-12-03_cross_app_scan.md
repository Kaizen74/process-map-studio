# Cross-app alignment scan, 3 December 2026

*Process Map Studio, for Eric. The four apps at their latest `main`: Capability Compass bee8698 (2 December), Org Modeling 496361c (2 December), AI Org Advisory Workbench 0457b19 (12 November), Process Map Studio 37ba8ac (2 December). Only fictional sample data was used.*

## How it was checked

Not by reading documents alone. Each app's own code produced and read the real files, on the Compass's current fictional samples (Arden, Belmar, Caldera):

- **The hand-off packet** (Compass → the other three): each app's own packet reader, on all three sample packets, which now carry stages (CC1).
- **The return files** (the other three → Compass): each app's real return file was produced from its own test fixtures and read by the Compass's own reader (`normaliseReturn`) and validator (`validateReturn`), loaded as the Compass's contract test loads them.
- **Org Modeling → Process Map Studio**: Org Modeling's real Belmar file, with role families and job titles (OM1), imported into a Process Map Studio test engagement.
- **The builds**: each app's own test suite.

## The builds

| App | Own checks | Result |
|---|---|---|
| Capability Compass | Contract suite | All passed |
| Org Modeling | Backend tests | 147 passed |
| Workbench | Backend tests | 181 passed |
| Process Map Studio | All 14 checks | 14 of 14 (2 December) |

## What lines up

- **One shared file format.** All three return files are `compass-return` 1.0. The Compass keeps every finding: Process Map Studio 23 of 23 (Arden) and 21 of 21 (Belmar), Org Modeling 13 of 13, Workbench 8 of 8. No refusals, no validation errors, no unknown kinds, no number dropped.
- **The packet.** Org Modeling and the Workbench accept all three samples. Process Map Studio accepts Arden and Belmar, and refuses Caldera in plain words ("names no pilot"), which is right for a scored-only unit.
- **The shared words and IDs** are used the same way in the code: the grades (confirmed, indicated, hypothesis), the reason classes (required, chosen, inherited), the topics, and `VS-nn`, `S-nn`, `RF-nn`, `RL-nnn`, `SOP-nn`, `Xn`, `Vn`.
- **OM1 is built (2 December) and matches.** Org Modeling sends each family's job titles, at most 80 characters, and anchor roles. Process Map Studio reads the titles, with the same 80-character limit. The Compass ignores both fields, as designed.
- **CC1 is built (2 December).** The packet carries 3 to 7 stages per value stream (`ST-n`), which matches Process Map Studio's own limit of 7. All three readers accept packets with stages.
- **Optional fields.** Process Map Studio can write every optional field the Compass reads: process owner, SOP owner and dates, steps run differently, differences between units. The fictional sample only leaves some of them empty.

## What does not line up, most important first

| # | What | Where it is fixed | Effect |
|---|---|---|---|
| 1 | **A job title can name two lanes.** Org Modeling puts "Shift Supervisor" in the Ramp handling family. Importing that file into a unit that already has a "Shift supervisor" lane adds "Shift Supervisor" as another name of Ramp handling, so the same words name two lanes. A draft then puts a step whose sources say "shift supervisor" in whichever lane comes first. | Process Map Studio (a bug) | The decision-rights finding "the shift supervisor signs off the load plan" can land in the wrong lane, and so on readout page 3 under the wrong role. |
| 2 | **Stages from the Compass are not read yet.** The packet carries them; Process Map Studio ignores them, so Eric types them again. The board kept in the Compass repository already says they "are listed from the Compass packet". | Process Map Studio (to build); the board until then | Typing them again can give a stage a different name in one unit. |
| 3 | **The Workbench shows code in a warning.** The Compass now sends each "not ready" item as a check, a level and a detail; the Workbench prints the raw entry: `{'check': 'Baseline version saved', 'level': 'must', ...}`. Org Modeling already words these properly. | Workbench | Not plain language; it looks broken. |
| 4 | **The Workbench file names no unit.** Its return file has no `country`, so the Compass can't warn when it is imported into the wrong unit's workspace. Process Map Studio and Org Modeling send it. The Workbench (12 November) also has no notion of units yet. | Workbench | A Belmar file imported into Arden goes unnoticed. |
| 5 | **The board's Build status is out of date.** In the Compass repository's copy, OM1 is still listed as "to come". | The board (Compass repository) | It misleads about what is built. |
| 6 | **The shared format document is out of date.** The Compass's `HANDOFF_FORMAT.md` still says "Nothing compares two published process maps yet", but Process Map Studio has compared units since 25 November. Its list of kinds also omits `variation`, `process_summary`, `sop`, `role_reason` and `role_family`; they are only listed under "New kind". | Compass | Builders reading it get the wrong picture. |
| 7 | **Old sample packets in tests.** Process Map Studio's and Org Modeling's test copies of the Arden and Belmar packets predate CC1, so neither app's own tests cover packets with stages. The Workbench tests only the older single-country Meridian packet. | Process Map Studio, Org Modeling, Workbench | A later change could break reading the newer packet unnoticed. (Today it reads fine: checked above.) |
| 8 | **The step file is not read yet.** The Workbench step file is written (13 columns) and nobody reads it (W1). The Stage and Stage order columns are not added yet. | Workbench (W1); Process Map Studio (the two columns) | Steps are typed into the Workbench by hand. |
| 9 | **Anchor roles are not used.** Org Modeling now says which Compass anchor role (`RL-nnn`) each family matches; Process Map Studio ignores it, so the "Compass role" of a lane is still set by hand. | Process Map Studio (optional) | A missed chance to fill the link automatically. |

## Done on 3 December (DECISIONS 131)

Process Map Studio's items are built and tested:
- **1:** a job title stays with the lane it already names, and Eric is told;
- **2:** stages are read from the packet, with their `ST-n`, and copied to other units;
- **7:** this app's test packets are the Compass's current samples;
- **8:** the step file ends with Stage and Stage order;
- **9:** a lane takes its Compass role from Org Modeling's anchor role when it is clear.

The end-to-end mock run across the four apps is in `2026-12-03_mock_run.md`.

## Recommended order

1. **Process Map Studio:** fix 1, then build 2 (read stages, keeping their `ST-n`), add the Stage and Stage order columns (8), refresh its test samples (7). Optionally use the anchor roles (9). One increment.
2. **Workbench:** paste W3 and W4 (`docs/sibling_change_requests/CR_workbench_readiness_and_unit.md`), then W1 and W2 when the step file is to be used.
3. **Compass:** paste the documentation fix (`docs/sibling_change_requests/CR_compass_docs_alignment.md`): the format document (6), and the board's status and stage wording (2 and 5).
4. **Org Modeling:** nothing required. Refreshing its test packets to the Compass's current samples is optional (7).
