# Change request for the Capability Compass: stages of a value stream

**Status, 3 December 2026: CC1 is built** (Compass 96f541e, 2 December), checked by the cross-app scan (DECISIONS 130). Process Map Studio reads them since 3 December (its DECISIONS 131): an engagement started from the hand-off lists the pilot's stages with their `ST-n`. CC2 is held back by the Compass (page 5 has no room).

*From Process Map Studio, 1 December 2026 (its DECISIONS 116), updated 2 December 2026 (DECISIONS 129). Approved by Eric. Optional: Process Map Studio works without it. Paste into the Capability Compass build session.*

## Why

Process Map Studio now maps a value stream one **stage** at a time, for example VS-02 Cargo acceptance to delivery (export): Accept & Secure, Build & Load, Store, Release & Extend. Each stage has a common list of steps (`S-nn`) shared by every unit, so units compare like for like.

Today the stages are typed in Process Map Studio for each engagement. Holding them in the Compass frame means:
- they are set once;
- they are copied to every unit like the rest of the frame;
- every app uses the same names.

The Compass's value chain "stages" (follow the money) are a different thing and stay as they are.

Nothing here changes a score, a grade or the return file.

## What was checked first

This request was written after reading the Compass code at `main` (1af2a2e, 25 November 2026): `docs/HANDOFF_FORMAT.md`, `app/js/handoff.js` (the `for_apps.process_map_studio` block), and `app/js/compare.js` (`normaliseReturn`, `returnExtras`, `unitProcesses`).

What Process Map Studio will keep doing, so the Compass needs **no change** to read its files:
- **One `process_summary` per value stream per unit.** When a unit has several stage maps, their figures are added up into one summary (`unitProcesses` keys by `VS-nn`, and a second summary would overwrite the first).
- **`step` findings use `S-nn`.** The code is the same for the same common step in every unit.
- **Differences go as `variation` findings,** with `reason_class` and `compared_with`.
- **Decision rights use the existing fields:** `on_paper`, `decided_by`, `accountable`, `accountable_contested`.
- **No new kinds or fields.** The return file stays `compass-return` 1.0.

## CC1: stages of a value stream (recommended)

1. **Where Eric sets them.** On a value stream chosen as a pilot (or a value-stream row), an ordered list of **3 to 7** stages (Process Map Studio refuses an eighth, and warns below three), each with:
   - name;
   - order;
   - optional "starts when" and "ends when".

   They are set in the home workspace and come into every unit through Review frame changes (additions and renames only, as for other frame items).
2. **ID.** Each stage gets an ID that is never reused. Proposed prefix `ST-n`, registered in `HANDOFF_FORMAT.md` §1 as "Stage of a value stream, minted by the Compass". A stage is written with its value stream, for example `VS-02 ST-1`.
3. **Packet.** `pilots[]` gains optional `stages: [{ ref, name, order, starts_when, ends_when }]`, and `for_apps.process_map_studio.engagements[]` repeats them. This is additive: format 1.x is unchanged and older readers ignore it.
4. **Process Map Studio will read them.** Today Eric types the stages on Process Map Studio's Setup (built, R1a). Once CC1 is released, Process Map Studio adds a small change on its side: when the packet carries stages, Setup lists them without typing; when it doesn't, Eric types them as today.

**Acceptance tests (in the Compass's contract and browser suites):**
- An eighth stage on one value stream is refused, in plain words.
- VS-02 with three stages shows in the home workspace and, after Review frame changes, in each unit, with the same refs.
- The packet carries `pilots[].stages[]`, and `validateHandoffPacket` accepts it.
- A packet without stages still validates.
- Renaming a stage keeps its ref; a deleted ref is never reused.
- The fictional samples in `docs/samples/countries/` gain stages, and `scripts/make_country_samples.js` rebuilds them.

## CC2: line up steps across units on readout page 5 (later, optional)

Readout page 5 shows per-value-stream totals from `process_summary`. Later, it could also line up `step` findings by `S-nn` across units: one row per common step, a column per unit, and the difference class from the matching `variation` finding, if any.

**Acceptance test:** three fictional units' step findings show on one row per `S-nn`, with "not mapped, by design" for units scored only, and the page still prints within its page limits.

## Not needed

- No spine import into the Compass.
- No new finding kinds.
- No new fields in the return file.
- No change to grades, scores or the readout's six-page structure.
