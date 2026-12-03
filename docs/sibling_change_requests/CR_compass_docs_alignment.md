# Change request for the Capability Compass: bring the shared documents in line with the code

*From Process Map Studio's cross-app scan, 3 December 2026 (its DECISIONS 130). For Eric to paste into the Compass build session. Documents only: no code, file format or test changes.*

## Why

The scan ran all four apps' code against the Compass's current samples at `main` (bee8698, 2 December 2026). The files line up. Three statements in the Compass repository's documents don't match what the apps do.

## D1: `docs/HANDOFF_FORMAT.md`

1. Under "What is true today, and what is not", the line "Nothing compares two published process maps yet. Process Map Studio rules that out today; …" is no longer true. Process Map Studio has compared two units' published maps since 25 November 2026 (More → Compare units), and sends the differences as `variation` findings (`Vn`) with `reason_class` and `compared_with`. Replace the line with that.
2. In §5, the `kind` row lists the original kinds only. Add the kinds that were added later, so the row is complete:
   - Process Map Studio: `variation`, `process_summary`, `sop`;
   - Org Modeling: `role_reason`, `role_family`.
3. In the `role_family` metrics row, add that since 2 December (OM1) Org Modeling also sends `titles` (job titles held in that unit, at most 80 characters) and `anchor_refs` (`RL-nnn`). Process Map Studio reads `titles` to name its lanes. The Compass ignores both, as it does any field it doesn't know.

## D2: `docs/workflow_board.html`

1. **Step "How work really runs, and who really decides"**, the Stages and common steps item: today Process Map Studio does not list the stages from the packet. Eric still adds them on Setup (reading them is planned on Process Map Studio's side). Until then, word it: "add the value stream's stages (3 to 7), using the same names as Compass → Hand-off → Stages".
2. **Build status tab:**
   - Org Modeling: OM1 is built (2 December), so it moves to "Built";
   - Process Map Studio's "Still to come" adds "reading the stages from the Compass packet".
3. **Footer:** add "reviewed against the code on 3 December 2026".

**Acceptance test:** the contract suite still passes. The board names no screen or behaviour that the app concerned doesn't have today, and names each change request as such.
