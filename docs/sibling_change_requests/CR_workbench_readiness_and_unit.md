# Change request for the AI Org Advisory Workbench: readiness wording and the unit on the return file

*From Process Map Studio's cross-app scan, 3 December 2026 (its DECISIONS 130). For Eric to paste into the Workbench build session. Small; neither changes scoring.*

## Why

The scan read the Workbench at `main` (0457b19, 12 November 2026). It ran the Workbench's own packet reader on the Capability Compass's current samples, and ran the Workbench's real return file through the Compass's own reader. Both work. Two small things don't line up with the other apps.

## W3: word the Compass's "not ready" items in plain language (recommended)

**What happens today.** The Compass now writes each open readiness item as an object: `{"check": "...", "level": "must" | "should", "detail": "..."}`. `backend/app/services/compass_service.py` (`validate_packet`, about line 145) turns each item into text with `str(o)`. So the warning reads:

> Capability Compass marked this hand-off as NOT ready (Not ready to hand off): {'check': 'Baseline version saved', 'level': 'must', 'detail': 'Use “Save version” …'}; …

**What to do.** Word each item as Org Modeling does (its `_readiness_item`):
- the check;
- then the detail in brackets;
- then " — required" when the level is `must`.

A plain string stays as it is.

**Acceptance tests:**
- The Compass's current `belmar_compass_handoff.json` (from `docs/samples/countries/` in the Compass repository) gives a warning that contains "Baseline version saved (Use “Save version” to freeze the baseline the scoreboard measures against) — required", and no `{` or `'check'`.
- A packet whose `open` items are plain strings gives the same warning as today.

## W4: say which unit the return file describes (recommended)

**What happens today.** Process Map Studio and Org Modeling put the unit in the return file's header as `country`, taken from the packet's `engagement.country`. The Compass flags a file whose `country` differs from the open workspace. The Workbench's return file has no `country`, so a Belmar file imported into the Arden workspace is not flagged.

**What to do.**
1. Keep the packet's `engagement.country` when a hand-off is applied (an engagement can hold one unit's packet).
2. Write it as `country` in the header of `return.json` (and in `return.txt`), only when known.
3. The return file test that checks the exact header keys gains `country` when the packet had one.

Nothing else changes: format `compass-return` 1.0 already allows the field.

**Acceptance tests:**
- Applying `belmar_compass_handoff.json` and downloading the return file gives `"country": "Belmar"`.
- The Compass's `normaliseReturn` reads it.
- The Meridian packet (no country) gives no `country` key, as today.

## Also

Refresh the test fixtures with the Compass's current three sample packets (they now carry `pilots[].stages`, CC1), so the Workbench's tests cover what the Compass writes today. W1 and W2 (`CR_workbench_step_import.md`) are unchanged.
