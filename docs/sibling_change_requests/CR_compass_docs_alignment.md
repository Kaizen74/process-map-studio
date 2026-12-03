# Change request for the Capability Compass: bring the shared documents in line with the code

*From Process Map Studio's cross-app scan, 3 December 2026 (its DECISIONS 130, 131, 132). For Eric to paste into the Compass build session. Documents only: no code, file format or test changes.*

## Why

The scan ran all four apps' code against the Compass's current samples at `main` (bee8698, 2 December 2026). The files line up. Some statements in the Compass repository's documents don't match what the apps do, and the board has moved on since 2 December.

## D1: `docs/HANDOFF_FORMAT.md`

1. Under "What is true today, and what is not", the line "Nothing compares two published process maps yet. Process Map Studio rules that out today; …" is no longer true. Process Map Studio has compared two units' published maps since 25 November 2026 (More → Compare units), and sends the differences as `variation` findings (`Vn`) with `reason_class` and `compared_with`. Replace the line with that.
2. In §5, the `kind` row lists the original kinds only. Add the kinds that were added later, so the row is complete:
   - Process Map Studio: `variation`, `process_summary`, `sop`;
   - Org Modeling: `role_reason`, `role_family`.
3. In §4 (what each app takes), the Process Map Studio table: add a row "`stages[]` (`pilot_ref`, `ref`, `name`, `order`, `starts_when`, `ends_when`) → the engagement's stages on Setup, each keeping its `ST-n`; read when the engagement is started from the packet (since 3 December 2026)".
4. In the `role_family` metrics row, add that since 2 December (OM1) Org Modeling also sends `titles` (job titles held in that unit, at most 80 characters) and `anchor_refs` (`RL-nnn`). Process Map Studio reads `titles` to name its lanes. The Compass ignores both, as it does any field it doesn't know.

## D2: `docs/workflow_board.html`

Replace `docs/workflow_board.html` with the owner's copy of 3 December 2026 (the file attached with this request, `workflow_board_3.html`; keep the name `workflow_board.html`). It was built on this repository's copy of 2 December and changes only:
- the hand-off step: set the stages before downloading the packets, because Process Map Studio takes them when an engagement starts from the packet;
- the Process Map Studio step: stages marked "From the Capability Compass" with their ST-n, one job title per lane, Compass roles from Org Modeling's matches, the step file's stage columns, and that stages are read once;
- the two hand-over cards (Org Modeling → Process Map Studio, Process Map Studio → Workbench);
- the Build status tab (3 December: OM1 built, Process Map Studio's new items, W3 and W4 recommended, D1 here);
- the footer.

**Acceptance test:** the contract suite still passes; the board opens with no console error; its steps and tabs work as before.
