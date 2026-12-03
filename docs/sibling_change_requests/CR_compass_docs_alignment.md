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

1. **Step "How work really runs, and who really decides"**, the Stages and common steps item: no change. Since 3 December (Process Map Studio DECISIONS 131), an engagement started from the hand-off lists the pilot's stages with their `ST-n`, as the board says.
2. **Build status tab:**
   - Org Modeling: OM1 is built (2 December), so it moves to "Built";
   - Process Map Studio: add to "Built" that it reads the stages from the packet, keeps each job title with one lane, takes a lane's Compass role from Org Modeling's anchor role, and ends the Workbench step file with Stage and Stage order (3 December).
3. **Footer:** add "reviewed against the code on 3 December 2026".

**Acceptance test:** the contract suite still passes. The board names no screen or behaviour that the app concerned doesn't have today, and names each change request as such.
