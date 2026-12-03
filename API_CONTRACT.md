# API Contract
*Any change here requires updating BOTH backend and frontend in the SAME increment — never leave them misaligned at a checkpoint. Edit this file first (PRD §6.1 rule 12).*

Base path `/api`. JSON unless noted. The server binds to `127.0.0.1` only.

Standard error shape for every endpoint (PRD §4):
```json
{"error": {"code": "PUBLISH_BLOCKED", "message": "Plain-language explanation", "details": {}}}
```

Endpoints are added here as each phase builds them. The full planned list is PRD §4.

Every response carries an `X-Request-ID` header. Error bodies also include it as `details.request_id`, so the screen's **Copy details** can give "error code · request ID" for bug reports.

**Only the app's own pages (deep review, 2026-10-19).** Every request, `/api` or not, must name the app's own host (`127.0.0.1`, `localhost` or `::1`, any port); otherwise `403 FOREIGN_HOST` ("This address isn't the app's own, so the app refused the request. Open the app at http://127.0.0.1:8000."). This stops DNS rebinding, where a web page's name is re-pointed at 127.0.0.1. A request that changes anything (`POST`, `PUT`, `PATCH`, `DELETE`) must also come from the app's own page: an `Origin` header, when sent, must be one of those hosts on the same port; without `Origin`, a `Sec-Fetch-Site` header, when sent, must be `same-origin` or `none`; otherwise `403 FOREIGN_SITE` ("This request came from another website, so the app refused it."). Reading (`GET`, `HEAD`, `OPTIONS`) needs no origin check: the app sends no CORS headers, so no other site can read an answer, and download links keep working. Every response also carries `X-Frame-Options: DENY`, `Content-Security-Policy: frame-ancestors 'none'` (no other site may show the app in a frame), `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`.

## System

### GET /api/health
Purpose: lets the launcher and tests confirm the app is running.
Request: none.
Response `200`:
```json
{"status": "ok", "app_version": "0.1.0", "prd_version": "1.5"}
```
Used by: `scripts/start.py` (waits for it before opening the browser). No screen uses it yet; the P0a placeholder page is static.

### Unknown `/api/...` path
Response `404` in the standard error shape with code `NOT_FOUND`.

## Static files (not part of `/api`)
`GET /` and any other non-API path serve the built frontend (`frontend/dist/index.html` and its assets). If the frontend has not been built yet, `GET /` returns a plain page saying "Run Setup first".

## Settings (PRD §3.4, §5.4) — phase P0b

Settings are stored in the private `.env` file in the app folder (never in the database or git) through `services/settings_store.py`, and take effect without restarting. For each setting, a non-empty value in `.env` wins, then the computer's environment variable, then the default in PRD §3.4. The API key is **never** returned: responses carry only `key_set` and `key_last4`.

### Settings object (returned by every Settings endpoint below)
```json
{"owner_name": "Owner", "model": "claude-opus-5-5", "effort": "high",
 "verifier_enabled": true, "web_research_enabled": false,
 "system_records_enabled": false, "gap_analysis_enabled": true, "value_enabled": false,
 "reality_views_enabled": false,
 "currency": "SGD", "default_timezone": "Asia/Singapore",
 "key_set": true, "key_last4": "x9Q2"}
```
`key_last4` is `""` when no key is set. Optional modules (decision A; a module switched off hides its screens and never deletes data): `system_records_enabled` (R7, 2026-10-08), the System records module, **off** by default (`SYSTEM_RECORDS_ENABLED`); `gap_analysis_enabled` (R10, 2026-10-13), the Gap analysis screen, **on** by default as before (`GAP_ANALYSIS_ENABLED`); `value_enabled` (R10), the value calculator with step dispositions (the panel's "Disposition and value" section and the Registers' "Disposition and value" list), **off** by default (`VALUE_ENABLED`); `reality_views_enabled` (P13a, 2026-10-13), the Reality views (P13), **off** by default (`REALITY_VIEWS_ENABLED`; its Settings switch arrives with the Reality screen in P13b). Regional (R10): `currency`, an ISO 4217 code for the value calculator (`CURRENCY`, default `SGD`); `default_timezone`, the time zone a new system log starts with (`DEFAULT_TIMEZONE`, default `Asia/Singapore`).

### GET /api/settings
Request: none. Response `200`: the settings object.
Errors: `500 IO` if the `.env` file can't be read.
Used by: Settings screen (`features/settings`), Home first-run checklist (`features/home`), via `hooks/useSettings`.

### PUT /api/settings/profile
Request: `{"owner_name": "Eric Yim"}` — 1 to 80 characters after trimming, no line breaks.
Response `200`: the settings object.
Errors: `422 VALIDATION` with a plain message (e.g. "Please enter your name (up to 80 characters)."); `500 IO` if `.env` can't be written.
Used by: Settings screen, "Your name" card.

### PUT /api/settings/key
Request: `{"anthropic_api_key": "sk-ant-..."}` — trimmed; must start with `sk-ant-`, no spaces or line breaks, 20 to 300 characters.
Response `200`: the settings object (masked: `key_set: true`, `key_last4`).
Errors: `422 VALIDATION` ("That doesn't look like a Claude API key. Keys start with sk-ant-. Copy it again from the Claude Console."); `500 IO`. Error bodies never echo the key.
Used by: Settings screen, "Claude connection" card.

### POST /api/settings/test-connection
Checks the saved key and the configured model with Anthropic's Models API (`GET /v1/models/{model}`; one retry on rate limits, never on a rejected key). Mocked in tests (`MOCK_CLAUDE=1`).
Request: none.
Response `200`:
```json
{"key_valid": true, "model_available": true,
 "capabilities": {"pdf_input": true, "structured_outputs": true},
 "message": "Connected. Your key works and claude-opus-5-5 is available."}
```
Outcomes, all `200` with a plain `message`: no key saved (`key_valid: false`, "Add your Claude API key first…"); key rejected (`key_valid: false`, "Your API key was rejected. Copy it again from the Claude Console and paste it here."); model not available (`key_valid: true, model_available: false`).
Errors: `503 AI_RATE_LIMIT` (Anthropic busy: "try again in a minute"); `500 IO` (Anthropic couldn't be reached: check the internet connection).
Used by: Settings screen, "Claude connection" card (Test connection).

### GET /api/settings/models
Lists the models available to the saved key, for the Model dropdown.
Response `200`:
```json
{"models": [{"id": "claude-opus-5-5", "display_name": "Claude Opus 5.5",
             "effort_levels": ["low", "medium", "high", "xhigh", "max"]}],
 "from_anthropic": true, "message": ""}
```
Without a key (or if the key is rejected) it returns only the configured model with `from_anthropic: false` and a message such as "Add your Claude API key to see every model available to you." `effort_levels` lists the levels the model reports as supported (from its `capabilities.effort`).
Errors: `503 AI_RATE_LIMIT`, `500 IO` as above.
Used by: Settings screen, "Model" card.

### PUT /api/settings/model
Request: `{"model": "claude-opus-5-5", "effort": "high", "verifier_enabled": true, "reading_model": "claude-sonnet-5-5"}` — `model` is a model ID (lower-case letters, digits, dots and dashes); `effort` one of `low`, `medium`, `high`, `xhigh`, `max`; `reading_model` (R2a, DECISIONS 123; optional, kept when left out) a model ID or `""` for "the same as the drafting model". The settings object carries `reading_model` (the ID in use for reading: the drafting model's when none is set). Error for a bad reading model: `422` field `reading_model`, the same message as for `model`.
Response `200`: the settings object.
Errors: `422 VALIDATION`; `500 IO`. (The change is written to the app log now and to the audit log once the database arrives in phase P1.)
Used by: Settings screen, "Model" card.

### PUT /api/settings/spending (2026-10-19)
The most one draft (or refresh) may cost. Request `{"draft_cost_limit_usd": 2.5}` (above 0, up to 1,000) or `{"draft_cost_limit_usd": null}` for no limit (the default). Response `200`: the settings object, which carries `draft_cost_limit_usd` (`null` when no limit). Errors: `422` (field `draft_cost_limit_usd`: "Enter an amount above 0 and up to 1,000, or leave it empty for no limit."); `500 IO`. Used by: Settings screen, "AI spending" card.

### PUT /api/settings/research (phase P10)
Turns external research (gap analysis B, PRD §3.11.2) on or off. Request `{"web_research_enabled": true}`. Response `200`: the settings object. Off by default; while off, nothing is ever sent to web search. Errors: `422` (field `web_research_enabled`: "Choose on or off."); `500 IO`.

### PUT /api/settings/modules (R7, 2026-10-08; PRD §5.4 Settings "Optional modules", decision A)
Switches optional modules on or off. Request any of `{"system_records_enabled": true, "gap_analysis_enabled": true, "value_enabled": true, "reality_views_enabled": true}` (a field left out keeps its value; R10 added the middle two, P13a the last, 2026-10-13). Each change is written to the audit log. Response `200`: the settings object. Switching off hides the module's screens and lenses and never deletes data. Errors: `422` (field named: "Choose on or off."); `500 IO`.

### PUT /api/settings/regional (R10, 2026-10-13; PRD §3.4 Settings item 9, §5.4 Settings "Regional")
Request any of `{"currency": "SGD", "default_timezone": "Asia/Singapore"}` (a field left out keeps its value). `currency`: three letters A–Z after trimming, upper-cased (an ISO 4217 code; the app does not convert amounts, it only labels them). `default_timezone`: an IANA time zone the computer knows (Python `zoneinfo.available_timezones()`). Response `200`: the settings object. Errors: `422 VALIDATION` with the field named ("Enter a three-letter currency code, for example SGD." · "Choose a time zone from the list, for example Asia/Singapore."); `500 IO`. Used by: Settings screen, "Regional" card. The System records upload form starts with `default_timezone`; a log's own time zone can still be changed.

### POST /api/settings/test-web-search (phase P10)
Checks that web search works for this key: one small search with a generic question ("published guidance on aircraft load control"), `max_uses` 1 (billed as one search by Anthropic). Mocked in tests. Response `200`: `{"available": true, "message": "Web search works for your Anthropic organisation."}`, or `available: false` with a plain message: no key saved; "Web search isn't enabled for your Anthropic organisation. See the README, 'If something goes wrong'." (the organisation has web search switched off in the Claude Console: Anthropic answers 400 saying web search is not enabled); key rejected. Errors: `503 AI_RATE_LIMIT`; `500 IO` (Anthropic couldn't be reached).

### GET /api/settings/usage
The AI calls the app has made, newest first, for the "AI usage" card. Usage only: never prompt or document text.
Request: `?limit=50` (1 to 500; default 50).
Response `200`:
```json
{"items": [{"id": "…", "created_at": "…", "job_id": "…", "stage_id": "S1_extract_interview",
            "prompt_version": "1", "model": "claude-opus-5-5", "input_tokens": 5120,
            "output_tokens": 830, "duration_ms": 14200, "status": "ok",
            "cache_read_tokens": 4100, "cache_write_tokens": 0}],
 "totals": {"calls": 12, "input_tokens": 61000, "output_tokens": 9800,
            "cache_read_tokens": 32000, "cache_write_tokens": 4100}}
```
`cache_read_tokens` and `cache_write_tokens` (R2a, DECISIONS 123): tokens of the call's instructions read from, or written to, the prompt cache; `input_tokens` counts only the rest. A call made before R2a shows 0.
`status`: `ok` · `error` · `mock` (answered from the offline test answers) · `invalid` (the answer didn't match the format; a repair call follows) · `repaired` (the repair call's answer matched) · `truncated` (the answer was cut off at the length limit) · `refused` (Claude declined to answer). Shown on the card as OK, Failed, Test answer, Wrong format, Repaired, Cut off and Declined. `totals` cover every call ever made, not just the rows returned.
Errors: `422 VALIDATION` (limit out of range). Used by: Settings screen, "AI usage" card (phase P3).

## Engagements and roles (PRD §4, §5.4 Setup) — phase P1

An engagement is one process being mapped. Deleting it removes all its rows **and its files** (`data/sources/<id>/`, `data/images/<id>/`). Every change writes an audit row (actor = the owner name from Settings).

### Engagement object
```json
{"id": "…", "name": "Load control", "process_name": "Aircraft load control",
 "trigger": "Flight scheduled", "end_point": "Final load sheet issued",
 "in_scope_roles": ["Load controller", "Ramp"], "out_of_scope": "Fuelling",
 "process_kpi": "Load sheet issued by T-10", "industry": "Aviation ground handling",
 "adjacent_industries": ["Air cargo"], "confidential_terms": ["Acme Ground Services"],
 "conventions": {"granularity": "standard", "label_style": "standard", "phase_naming": "sme"},
 "trigger_external": false, "end_point_external": false, "every_flow": false,
 "status": "active", "created_at": "2026-09-26T09:00:00+00:00", "updated_at": "…"}
```
Rules: `name` 1–120 characters (required). Text fields up to 2,000 characters. List fields (`in_scope_roles`, `adjacent_industries`, `confidential_terms`): up to 50 items, each 1–120 characters, duplicates (ignoring case) removed, no line breaks. `confidential_terms` are company, client, site and system names that must never be sent to web research (PRD §3.11); they are **not** redacted from the app or internal exports.

### POST /api/engagements
Request: `{"name": "…"}` plus any scope fields. Response `201`: the engagement object.
Errors: `422 VALIDATION` with `details.field`.
Used by: Home (New engagement).

### GET /api/engagements
Response `200`: list, newest first, of the engagement object plus
`{"latest_version": null | {"label": "v0.1", "state": "draft"}, "review_progress": {"reviewed": 0, "total": 0}, "sources_count": 0}`.
Used by: Home engagement cards.

### GET /api/engagements/{id} · PATCH /api/engagements/{id} · DELETE /api/engagements/{id}
GET → `200` engagement object. PATCH → any scope fields (same rules) → `200` engagement object. DELETE → `204`, removes rows and files.
**Mapping conventions** (C7a, 2026-10-06; PRD Appendix E tier 2, §5.4 Setup, criterion 58): the engagement object also has `"conventions": {"granularity": "standard", "label_style": "standard", "phase_naming": "sme"}` (these defaults until Eric sets them). `granularity`: `coarse` (8–12 steps) · `standard` (12–20) · `fine` (20–25); `label_style`: `standard` (verb + object, at most 5 words) · `sme` (the SME's own everyday name for the step, where there is one; added to the glossary with a plain meaning); `phase_naming`: `sme` · `standard`. PATCH sends the whole `conventions` object (`422` naming `conventions.<field>` for an unknown value); a change writes the "Edited process scope" audit row. They take effect at the next draft or refresh: S2 (canonicalise) and S4 (assemble) receive `<conventions granularity="…" label_style="…" phase_naming="…"/>` with their data when any setting differs from the defaults (with the defaults nothing extra is sent: the codebook already states them), and follow them, departing only with a stated reason.
**Outside the organisation** (E1, 2026-10-15; Eric's decision, DECISIONS 51): the engagement object also has `"trigger_external": false, "end_point_external": false` (booleans; `false` until Eric ticks them on the scope card): whether the process starts from, or ends with, something outside the organisation (a customer, a supplier, an authority). PATCH accepts either (`422` naming the field when the value is not `true` or `false`); a change writes the "Edited process scope" audit row. Read by the Reality views' Typical case (RV7), which draws an "Outside the organisation" lane when either is `true` (PRD §3.18.3); nothing else changes.
**One flow or every flow** (2026-10-28, Eric's cargo manual; DECISIONS 81): the engagement object also has `"every_flow": false` (boolean; `false` until Eric ticks "Map every flow in these documents (overview)" on the scope card). PATCH accepts it (`422` naming the field when the value is not `true` or `false`); a change writes the "Edited process scope" audit row. It takes effect at the next draft or refresh. Unticked, S2 (canonicalise) receives `<flow scope="one_flow" trigger="…" end_point="…" out_of_scope="…"/>` (names hidden, escaped) when the scope card names a trigger or an end point, builds steps only for that flow and lists the claims about other flows in `outside_flow`; those claims get status `outside_flow` (B.18), never reach a step, S3–S5 or the rejected claims, and are listed by GET /versions/{vid}/outside-flow. Ticked, S2 receives `<flow scope="every_flow"/>` and maps every flow in the documents, at `coarse` granularity unless the conventions say otherwise. With neither a trigger nor an end point, nothing extra is sent (the claims are mapped as given, as before).
Errors: `404 NOT_FOUND` ("That engagement doesn't exist. It may have been deleted."); `422 VALIDATION`.
Used by: Setup screen (scope card), Home (delete, from P1 UI), top bar (engagement name).

### POST /api/engagements/{id}/another-flow
Map another flow from these sources (2026-10-28; DECISIONS 81). Request: `{"name": "Export", "trigger": "…", "end_point": "…", "out_of_scope": "…"}` (`name` required; the others optional, default `""`; same rules as the scope card). Response `201`: the new engagement object.
The new engagement gets the first one's `process_name`, `in_scope_roles`, `industry`, `adjacent_industries` and `conventions`; every role (name, aliases, lane order); every redaction term (names to hide and confidential terms, with their replacements); and every source as already read: the file copied into `data/sources/<new id>/`, the source details, every passage (corrections and speaker mappings included, speakers mapped to the new engagement's roles) and its PDF pictures as suggestions (files copied into `data/images/<new id>/`). No reading job and no AI call. Nothing of the first engagement's map, claims, answers or system records is copied, and the first engagement is not changed. Audit row "Started another flow from these sources" on the new engagement, `after` = the scope sent plus `{from_engagement, sources, roles, names_to_hide}`.
Errors: `404 NOT_FOUND` (the first engagement); `409 CONFLICT` "<file> is still being read. Try again when every document is ready." (a copy of a document still being read would never be read); `422 VALIDATION` with `details.field` (as POST /engagements).
Used by: Setup → "Another flow in these documents" → "Map another flow from these sources…".
**Roles to bring along (2026-10-31, Eric; DECISIONS 93):** the request may also carry `"role_ids": ["…"]`, the first engagement's roles to copy; left out (or `null`), every role is copied as before. The copied roles keep their order, numbered 1…N without gaps. A speaker mapped to a role left behind is copied unmapped (Eric maps it again on Sources). `422` "Choose roles of this engagement." (`details.field: "role_ids"`) when an ID isn't one of the first engagement's roles. The audit row's `roles` is the number copied.

### Role object
```json
{"id": "…", "engagement_id": "…", "name": "Load controller", "aliases": ["LC"],
 "is_system": false, "lane_order": 1}
```

### GET /api/engagements/{id}/roles
Response `200`: roles in lane order (1 = top lane). Used by: Setup screen (Roles and lanes).

### POST /api/engagements/{id}/roles
Request: `{"name": "…", "aliases": [], "is_system": false}` — name 1–80 characters, unique in the engagement (ignoring case). The new role goes to the bottom lane.
Response `201`: role. Errors: `404`, `409 CONFLICT` ("There is already a role called …"), `422`.

### PATCH /api/roles/{rid}
Request: any of `{"name", "aliases", "is_system", "lane_order"}`. Setting `lane_order` to *n* moves the role to lane *n* and renumbers the others (1…N, no gaps).
Response `200`: role. Errors: `404`, `409`, `422`.
Used by: Setup screen (rename, aliases, system toggle, reorder).

### DELETE /api/roles/{rid} (2026-10-31; DECISIONS 93)
Remove a role nothing uses. Response `204`. The roles below it move up a lane (1…N, no gaps). Audit row "Removed role" (`before`: name, aliases, system role, lane).
A role in use stays: `409 CONFLICT` "<Role> can't be removed: <reasons>." with the reasons joined by "; ", each only when it applies: "n steps use it (“…”, “…” and n more)" (its lane, a RACI letter or a decision's decider, in any version, published ones included, since a published map never changes) · "a speaker in an interview is mapped to it" · "an interviewee profile names it" · "a system log's events are mapped to it" · "it has an hourly cost" · "an intent statement names it as owner" · "a discrepancy names it as decision owner". Errors: `404` ("That role doesn't exist. It may have been removed.").
Used by: Setup → Roles and lanes → Remove.

### PUT /api/settings/model (change)
Now also writes an audit row (`target_type: "settings"`, before/after model, effort, verifier).

## Capability Compass hand-off (2026-11-12, Eric's brief "shared language and hand-off"; DECISIONS 95)

Optional: every endpoint here is extra. An engagement made without a hand-off has `"compass": null` and works exactly as before.

### POST /api/compass/preview
Read a `compass-handoff` file and say what it would create. Applies nothing. Request: `{"handoff": { …the file's JSON… }}`.
Response `200`:
```json
{"key": "MERIDIAN", "organisation": "Meridian Group (fictional demo)", "generated_at": "2026-11-12T00:00:00.000Z",
 "ready": true, "verdict": "Ready to hand off", "open": [],
 "pilots": [{"ref": "VS-01", "cluster_ref": "CAP-04", "cluster_name": "Commercial Leadership",
             "name": "MERIDIAN VS-01 Bid to contract renewal", "process_name": "Bid to contract renewal",
             "process_kpi": "Win rate on renewals; …", "industry": "Aviation, Logistics & Transportation",
             "in_scope_roles": ["Head of Pricing / Revenue Management", "…"],
             "interview_prompts": ["CAP-04.People People is Early: …"],
             "cell_refs": ["CAP-04.Structure", "CAP-04.People", "CAP-04.Process", "CAP-04.Culture"]}],
 "principles": [{"ref": "P1", "text": "Decisions are made at the station, by one named role.",
                 "refuted_by": "Event records showing a different role deciding in more than one case in five."}]}
```
- **Stages (CC1; DECISIONS 131):** each pilot also carries `"stages": [{"ref": "ST-1", "name": "Request and qualify", "order": 1, "starts_when": "…", "ends_when": "…"}]` from the packet's `pilots[].stages`, else its `for_apps.process_map_studio.engagements[]` entry's copy; in `order`, only refs `ST-n` with a name, no repeated ref, at most 7, names cut to 80 and the two texts to 200 characters; `[]` when the packet has none. Creating an engagement from the hand-off (`POST /api/engagements` with `compass`) adds them as the engagement's stages, unlocked and with no steps, each keeping its ref as `compass_ref`; the audit row's `after` adds `"stages": n`.
- Pilots are in the file's `pilots[]` order; each is matched to its `for_apps.process_map_studio.engagements[]` entry by process name (else by the pilot ref in the entry's name); a pilot without an entry is offered with its own name and KPI and no roles or prompts.
- Every ID (`key`, `ref`, `cluster_ref`, `cell_refs`, principle `ref`) is returned exactly as written in the file. Unknown fields are ignored; any `format_version` `1.x` is accepted.
- `ready: false` is a warning for the screen (with `verdict` and `open`), never a refusal.
- Errors `422 VALIDATION` (`details.field: "handoff"`), each in plain language: "This isn't a Capability Compass hand-off file (its format is “…”, not “compass-handoff”)." · "This hand-off is version … . This app reads version 1 files." · "This hand-off has no engagement key, so its IDs can't be kept. Export it again from Capability Compass." · "This hand-off names no pilot for Process Map Studio." · "Pilot VS-01 points to cluster CAP-99, which isn't in this file. Export it again from Capability Compass."

### POST /api/engagements with a hand-off
The create request may also carry `"compass": {"handoff": { …the file… }, "pilot_ref": "VS-01"}` and `"role_names": ["…"]`. The scope fields are whatever Eric left in the form (pre-filled from the preview; his edits win). The file is read again on the server with the same rules and errors as the preview (`422` also for "Pilot VS-09 isn't in this hand-off.", `details.field: "compass"`).
- The engagement stores, exactly as received: `{"key", "pilot_ref", "cluster_ref", "cluster_name", "cell_refs", "interview_prompts", "ready", "generated_at"}`, returned on the engagement object as `"compass"` (else `null`). Nothing else of the file is stored: no charter text beyond the principles below, no value figures.
- `role_names`: a role (lane) is created for each, in order (names as for `POST …/roles`; duplicates ignored). Without `role_names` no role is created.
- `charter.principles[]` become the engagement's "What we are testing" items (below), verdict `open`.
- `interview_prompts` are kept only as suggested probes for interview guides. They are never a claim, a step or a source.
- Audit row "Created engagement" with `after` also holding `{"compass": {"key", "pilot_ref", "cluster_ref"}, "roles": n, "testing": n}`.
- `PATCH /api/engagements/{id}` never changes `compass`.

### What we are testing: GET · POST /api/engagements/{id}/testing · PATCH · DELETE /api/testing/{tid}
The design principles from the hand-off and any operating-model hypothesis Eric adds by hand, each with the verdict he sets.
Item: `{"id", "ref": "P1", "text", "refuted_by", "origin": "compass" | "owner", "verdict": "open" | "supported" | "refuted", "evidence_refs": ["X2", "S-04"], "note": ""}`. `GET` → items in the order added.
- `POST` `{"ref": "H2", "text": "…", "refuted_by": "…"}`: `ref` is typed, never minted here: `P` or `H` and a number (`422` "Give the ID as written in the other app, for example H2 or P5.", field `ref`); unique in the engagement ignoring case (`409` "There is already an item H2."); `text` one line of 1–300 characters; `refuted_by` up to 300. Response `201`, origin `owner`.
- `PATCH` any of `{"verdict", "evidence_refs", "note", "text", "refuted_by"}`: `verdict` one of the three (`422` "Choose open, supported or refuted."); `evidence_refs` up to 20 codes, each a step (`S-04`), discrepancy (`X2`) or intent (`I1`) code (`422` "Use step, discrepancy or intent codes, for example S-04, X2 or I1.", field `evidence_refs`); `note` one line up to 300. `text` and `refuted_by` of a `compass` item can't be changed (`409` "This principle came from the hand-off, so its wording stays as received."). A verdict other than `open` needs at least one code (`422` "Add the step or discrepancy codes this verdict rests on.").
- `DELETE` → `204`; a `compass` item can't be deleted (`409` "This principle came from the hand-off. Leave its verdict open if it wasn't tested.").
- No text may contain a name on the hidden-names list ("… contains a name from your list of names to hide. Use the role instead."). Audit rows "Added testing item" · "Set testing verdict" · "Edited testing item" · "Removed testing item". Errors `404` ("That engagement doesn't exist…", "That item doesn't exist.").
Used by: Home → New engagement → "Start from a Capability Compass hand-off"; Setup → Capability Compass card and What we are testing card.

### Shared codes and the shared grade (2026-11-12, DECISIONS 96)

Additions to existing responses; nothing is removed.

- **Step code.** Every element in `GET /api/versions/{vid}/graph` (and `GET /api/elements/{eid}`, and the Graph JSON download) has `code`: `"S-01"`, `"S-02"` … for an activity, decision or approval, `null` for start and end. A code belongs to the engagement and the step's `stable_key`: it is given once, in process order, the first time the map is read; it is the same in every later version, after a refresh, a reopen and a republish; a step added later takes the next number; a code is never given to another step.
- **Intent code.** Every statement in `GET /api/engagements/{id}/intent` has `code`: `"I1"`, `"I2"` … once it is confirmed, `null` before. Never reused, also after a statement is deleted.
- **Hand-off key and pilot.** `graph.process` has `engagement_key` and `pilot_ref`, exactly as received from the hand-off; both `null` for an engagement made without one.
- **Grade.** Every discrepancy (`GET /api/versions/{vid}/discrepancies` items, and `codes[]` of `GET /api/versions/{vid}/reality`) and every gap finding (`GET /api/gap-analyses/{aid}`) has `grade`: `{"grade": "confirmed" | "indicated" | "hypothesis", "suggested": …, "chosen_by_owner": bool, "rules_version": "1"}`. The suggestion is a rule, not an AI call: a system record and at least one other source → `confirmed`; at least one verified source → `indicated`; inferred, recommended from outside practice, needing a check, or unverified → `hypothesis`. The grade is a label: provenance (O / I / R), the grounding checks, verdicts and the map are unchanged by it. A discrepancy no longer seen has `grade: null`. A published version's Reality snapshot keeps the grades it was published with.

#### PUT /api/discrepancy-items/{item_id}/grade

- Request `{"grade": "confirmed" | "indicated" | "hypothesis" | null}` (`null`: back to the suggested grade).
- Response `200`: `{"item_id", "code", "grade_chosen"}`. Audit row "Set discrepancy grade" when it changed.
- Errors: `422 VALIDATION` "Choose Confirmed, Indicated or Hypothesis." (`details.field: "grade"`); `404 NOT_FOUND` "That discrepancy doesn't exist."

#### PUT /api/gap-findings/{fid}/grade

- Request as above. Response `200`: the finding (as in `GET /api/gap-analyses/{aid}`) with its new `grade`. Audit row "Set gap finding grade" when it changed.
- Errors: `422 VALIDATION` as above; `404 NOT_FOUND` "That finding doesn't exist.; `409 CONFLICT` "This report is finalised and can't be changed."

Downloads: the Master Process Map and the interactive map show the step code before each step's name and, for a map from a hand-off, a line "Engagement key … · pilot …"; the RACI CSV has a first column `Code`.

Used by: Review (step panel overline, banner chip for key and pilot), Reality → Intent and Discrepancies cards, Gap analysis finding cards.

### Capability Compass return file and suggested probes (2026-11-12, DECISIONS 97)

#### GET /api/versions/{vid}/compass-return?fmt=json|md&cells=

What a **published** version found, in the `compass-return` 1.0 shape the other apps read, as a download. `fmt=json` (default) is the file; `fmt=md` is the same content as readable text. `cells` is a comma-separated list of cell IDs **from the engagement's hand-off** (`compass.cell_refs`) to add to every finding's `relates_to`.

```
{ "format": "compass-return", "format_version": "1.0", "generated_at": "2026-11-12T09:00:00+00:00",
  "source_app": "process-map-studio", "engagement_key": "MERIDIAN",
  "findings": [ { "ref": "S-03", "kind": "step", "title": "Special loads OK?",
                  "detail": "Decision in the Load controller lane. Work type: clear. Decided by rule-based.",
                  "grade": "indicated", "figure": "", "relates_to": ["VS-01", "CAP-04"],
                  "source_note": "Observed in 2 documents, 1 interview." } ] }
```

- `kind` and `ref`: `step` (`S-nn`; work type and rule-based or judgment in `detail`) · `discrepancy` (`Xn`; its figure with the evidence label, e.g. "38% of cases (measured)"; the grade the Reality view shows) · `intent` (`In`; Met, Not met or Not yet known; the target in `figure`) · `knowledge_risk` (the step's `S-nn`) · `hypothesis_verdict` (the `P`/`H` ID exactly as received or typed; Supported, Refuted or Open and the codes behind it). No ID is made here.
- `grade`: `confirmed` · `indicated` · `hypothesis`. A step observed in a checked source is Indicated, otherwise Hypothesis; an intent result that is known is Indicated; a verdict is as sure as the findings it rests on, and Open is a Hypothesis.
- `relates_to`: the pilot ref and its cluster, then the cells Eric added, exactly as received.
- Discrepancies and intent come from the version's frozen Reality snapshot, so every figure is the one the Reality views show; they are included while the Reality views are switched on.
- Never in the file: quotes, source or transcript text, source file names, people's names, names on the redaction list, images, the API key. Names are hidden first; a file that would still hold a hidden name or anything shaped like a key is not handed out.
- Errors: `404 NOT_FOUND` unknown version · `409 CONFLICT` "Publish a version first: the return file is made from a published map." · `409 CONFLICT` "This engagement didn't start from a Capability Compass hand-off, so there is no engagement key to return findings under." · `422 VALIDATION` "Choose cells from this engagement's hand-off." (`details.field: "cells"`) · `422 VALIDATION` "Choose JSON or readable text." (`details.field: "fmt"`) · `409 CONFLICT` when a hidden name would have been in the file. Audit row "Exported compass-return".

#### Suggested probes

`GET /api/engagements/{id}/interview-guide?profile_id=` also returns `suggested_probes`: the hand-off's interview prompts for the pilot (a prompt holding a hidden name is left out); `[]` for an engagement made without a hand-off. They are shown beside the guide and are never questions of the guide, sources, claims or steps: nothing from the hand-off passes the grounding checks or reaches the map.

Used by: Exports → Capability Compass return file card (shown only for an engagement from a hand-off); Interview → guide editor.

## Stages and common steps (PRD §3.21, R1a; DECISIONS 118)

An engagement maps one value stream in one unit. Its **stages** (L2) each hold a **common step list** (the spine, L3): 8 to 15 steps, the same in every unit. Until a stage is locked its steps can be added, renamed, retyped, reordered and removed. **Lock** gives each step its `S-nn` code, in order, from the engagement's code register (the same register as the map's steps, so a code is never given twice). After the lock a step can be renamed or have its milestone changed, and steps can be added: for every unit (`local: false`) or only this unit (`local: true`, shown "only in <unit>"). Nothing locked is removed, retyped, reordered or recoded. A stage is never unlocked.

### GET /api/engagements/{id}/spine
Response `200`:
```json
{"stages": [{"id": "…", "name": "Accept & Secure", "order": 1, "starts_when": "Cargo arrives at the terminal",
             "ends_when": "Accepted, ready for carriage", "locked_at": null, "compass_ref": null,
             "steps": [{"id": "…", "code": null, "name": "Book truck-dock slot", "kind": "activity",
                        "order": 1, "milestone": "", "local_to": ""}]}],
 "max_steps": 15, "codes_from": 1}
```
- `codes_from`: the number the next code will take (a draft made before the spine may already hold S-01 to S-126; then the common steps start at S-127).
- Errors: `404`.

### POST /api/engagements/{id}/stages · PATCH /api/stages/{sid} · DELETE /api/stages/{sid}
- **POST** body: `{"name": "Accept & Secure", "starts_when": "…"?, "ends_when": "…"?}`. Returns `201` and the spine (as GET).
- **PATCH** takes any of `name`, `starts_when`, `ends_when`, and `order` (1 = first; the others move along), and returns the spine.
- **DELETE** returns the spine. It is allowed only for a stage not yet locked.
- Names are 1–80 characters and unique in the engagement; "starts when" and "ends when" are at most 200 characters; at most 7 stages (12 until R2c, DECISIONS 125).
- A name on the list of names to hide is refused: "Name the work, not the person."
- Errors:
  - `404` "That stage doesn't exist.";
  - `409 CONFLICT` "This stage is locked: its steps' codes may already be in other units and apps.";
  - `422` with `field`: "Type the stage's name." · "There is already a stage called Accept & Secure." · "An engagement holds at most 7 stages: merge stages." · "Keep it under 200 characters.".
- Audit: "Added stage", "Edited stage", "Removed stage".

### POST /api/stages/{sid}/steps · PATCH /api/spine-steps/{stid} · DELETE /api/spine-steps/{stid}
- **POST** body: `{"name": "…", "kind": "activity"|"decision"|"approval", "milestone": ""?, "after_id": "…"?, "local": false?}`. `after_id` places the step after that step (default: at the end). Returns `201` and the spine.
  - Before the lock, `local` must be false.
  - After the lock the new step gets its code at once, placed last.
- **PATCH** takes any of `name`, `kind`, `milestone` and `order`, and returns the spine. After the lock, only `name` and `milestone`.
- **DELETE** returns the spine. Allowed before the lock only.
- Names are 1–120 characters; a milestone is at most 40 characters; at most 15 steps in a stage (DECISIONS 116 D4).
- Errors:
  - `404` "That step doesn't exist.";
  - `409 CONFLICT` "This step is locked: only its name and milestone can change." · "Lock the stage first: a step for one unit only is added after the common list is agreed.";
  - `422` with `field`: "Type the step's name." · "Choose activity, decision or approval." · "A stage holds at most 15 steps: fold the rest into a step's checks, or split the stage." · "Name the work, not the person.".
- Audit: "Added common step", "Edited common step", "Removed common step".

### POST /api/stages/{sid}/lock
Gives the codes and locks the stage. Returns the spine.
- Errors:
  - `409 CONFLICT` "This stage is already locked.";
  - `422` "A stage needs at least 2 steps before it is locked." (`field: steps`).
- Audit "Locked stage" with the codes.

### Copying to another unit
`POST /api/engagements/{id}/another-country` now also works when the engagement has a **locked stage**, even before anything is published (previously a published version was required). It copies every stage with its steps, their codes (claimed in the new engagement's register, so the same step has the same `S-nn` in both) and `local_to` as they are. Stages not yet locked are copied unlocked, without codes.
- The 409 for an engagement with neither becomes: "Publish a version of this engagement, or lock a stage's common steps, first: another unit starts from either."

## The common steps of a draft (PRD §3.21, R2b; DECISIONS 124)

A draft of an engagement with at least one locked stage runs in **spine mode**: S2 is replaced by `S2_fit` (reading model, locked instruction file `S2_fit` v1), which says which common step each checked claim describes (a claim may describe several; a code not in the spine or a claim not supplied is ignored). Without AI, every common step at least one claim fits becomes a map step with its name, kind and code (stable key `spine:<step id>`); its lane comes from the roles its claims name (activity: responsible; approval: accountable, else responsible; decision: decider, else responsible), matched to the role list only, and only if the claims name that role (G5); a phrase that is no lane's name or other name leaves the step without a lane and is listed once (R1d `role_phrases`). A common step no claim fits is not drawn. Claims that fit no step are grouped by source section as **candidates**. After S4 the stages become the map's phases, in order. Drafts of engagements without a locked stage are unchanged.

### GET /api/versions/{vid}/common-steps
Response `200`:
```json
{"spine_mode": true, "no_evidence": 1,
 "stages": [{"id": "…", "name": "Load and close", "order": 2,
             "steps": [{"id": "…", "code": "S-07", "name": "Brief the captain", "kind": "activity",
                        "on_map": false, "element_id": null}]}],
 "candidates": [{"id": "…", "source": "jd_load_control_lead.docx", "section": "", "status": "open",
                 "resolution": "", "claims": [{"id": "…", "text": "…", "quote": "…"}]}]}
```
- `no_evidence`: the common steps of the locked stages not on this draft ("No evidence yet").
- `candidates[].status`: `open`, `new_step`, `detail` or `out`; `resolution` says what was chosen. Names on the hide list are hidden in sections, texts and quotes.
- Without a locked stage: `{"spine_mode": false, "stages": [], "no_evidence": 0, "candidates": []}`.
- Errors: `404` "That version doesn't exist."

### PUT /api/spine-candidates/{cid}
Body: `{"action": "new_step", "stage_id": "…", "name": "…", "kind": "activity"}` (a new common step at the end of that locked stage, with the next code; drawn at the next refresh) · `{"action": "detail", "element_id": "…"}` (the facts become evidence of that step of this draft) · `{"action": "out"}` (the facts are listed under Review → Outside this flow). Returns the view (as GET).
- Errors: `404` "That group of facts isn't listed any more."; `409` "This version is published: open a new draft to change what it holds." · "This group of facts has already been decided."; `422` "Choose the stage the new common step belongs to." (`stage_id`) · "Choose the step these facts are detail of." (`element_id`), and the common step name checks of R1a.
- Audit "Decided facts that fit no step" with the action.

### GET /api/versions/{vid}/review-queue (R2d; DECISIONS 126)
Review by exception on a draft made on common steps. Response `200`:
```json
{"spine_mode": true, "total": 5, "limit": 20, "rejected_claims": 0,
 "items": [{"kind": "decision_rights", "title": "Decision rights unclear: S-05 Deviation in limits?",
            "detail": "More than one role is accountable, or the accountable role is contested. Settle who is accountable, then confirm the step.",
            "element_id": "…", "code": "S-05"},
           {"kind": "no_evidence", "title": "No evidence yet: S-07 Brief the captain (Load and close)", "detail": "…", "element_id": null, "code": "S-07"}]}
```
- `items`: at most `limit` (20), ranked by kind, then the common step order: `decision_rights` (an unreviewed decision or approval whose A is contested or held by two roles) · `role_conflict` (an unreviewed step contested on `ownership`) · `no_evidence` (a locked common step not drawn; `element_id: null`) · `candidate` (an open group of facts that fit no common step; `element_id` and `code` null) · `partial` (an unreviewed step with `needs_check`) · `low_confidence` (an unreviewed step with confidence below 0.50). `total` counts them all; confirming, editing or rejecting a step settles its items. Titles: "Decision rights unclear: {code} {label}", "Sources disagree on who does it: …", "No evidence yet: {code} {name} ({stage})", "Facts that fit no common step: {source} · {section}", "Only partly supported: …", "Thin evidence: …"; the thin-evidence detail starts "Its evidence is thin (confidence 0.30)." `rejected_claims`: how many claims the register lists.
- A draft not made on common steps: `{"spine_mode": false, "total": 0, "limit": 20, "items": [], "rejected_claims": n}`. Names hidden. No AI; nothing changes. Errors: `404` "That version doesn't exist."
- **Confirm the remaining steps (R2d):** on common steps `POST …/accept-remaining` also leaves for Eric every unreviewed step with a `decision_rights`, `role_conflict` or `low_confidence` item (reasons "Decision rights unclear: settle who is accountable first." · "The sources disagree about who does it: check its lane first." · "Thin evidence: check it first."), as it always left partly supported ones, and `GET …/next-steps` counts the same in `bulk`, with the `review_steps` detail "Deal with the review queue first; then confirm the remaining 2 that raised no item." (or "Each one raised a review queue item: open them from the queue."). Review labels the button "Confirm the remaining n steps…". Its audit row lists every step it confirmed.
- **Questions (R2d):** on common steps S5 has no per-phase limit; it keeps at most 15 questions about steps, ranked contested, a common step with no evidence yet, partial support, documented only, inferred, low confidence. A common step with no evidence yet gets the templated question 'No passage read describes "S-07 Brief the captain" (stage Load and close). Is it done in practice, and who does it?' with reason `no_evidence` ("No evidence yet"), no step and no AI call. Claude's open questions (`gap`, G8), work-type and order questions are still all asked.

## A role list per unit (PRD §3.21, R1d; DECISIONS 121)

A unit's lanes come from a **role list**: each lane may carry the Org Modeling **role family** it is (`family_ref`, `RF-nn`), the same code in every unit, besides its Capability Compass anchor role (`compass_role_ref`, DECISIONS 113). The list is typed on Setup or imported from the unit's Org Modeling return file. With **lanes from the list only** (`lanes_from_list`), a draft never makes a lane from a phrase in a source: a step whose sources name a role by a phrase that is neither a lane's name nor one of its other names is left without a lane ("To place"), and the phrase is listed once for Eric to map to a lane. Mapping keeps the phrase as that lane's other name, so later drafts and refreshes use it, and places the waiting steps of the current draft in that lane. Without the switch, drafts make lanes from phrases as before.

### Roles
- `GET /api/engagements/{id}/roles` items and `PATCH /api/roles/{rid}` gain `family_ref`: `"RF-03"` or `null`. PATCH takes `family_ref` (`RF-` and 1–3 digits, or null to unlink). Errors `422` with `field: family_ref`: "Type a role family code such as RF-03, or leave it empty." · "Another lane already is RF-03 (Ramp handling)."
- `POST /api/engagements/{id}/another-country` also copies each lane's `family_ref` and `lanes_from_list`.

### GET /api/engagements/{id}/role-list · PUT /api/engagements/{id}/role-list
Response `200`:
```json
{"lanes_from_list": true, "families_linked": 5,
 "phrases": [{"id": "…", "phrase": "staff identifying the irregularity", "status": "open",
              "role_id": null, "waiting": 3}]}
```
- `phrases`: those still `open`, then those `mapped` (with `role_id`), most waiting first; `dismissed` ones are left out. `waiting`: the steps of the current draft that still have no lane and wait for this phrase.
- PUT body `{"lanes_from_list": true}`; returns the same. Audit "Set lanes from the role list" (on/off).
- Errors: `404` "That engagement doesn't exist. It may have been deleted."

### PUT /api/role-phrases/{pid}
Body `{"role_id": "…"}` maps the phrase; `{"role_id": null, "dismiss": true}` stops listing it. Returns the role list (as GET) with `"placed": n`, the steps of the current draft placed in the lane.
- The phrase is added to the lane's other names (unless one of them already). Only steps still without a lane are placed; nothing else changes. A step placed this way is unreviewed, as before.
- Errors: `404` "That phrase isn't listed any more." · "That role doesn't exist. It may have been removed."; `422` "Choose a lane, or dismiss the phrase." (`role_id`).
- Audit "Mapped a role phrase" / "Dismissed a role phrase".

### POST /api/engagements/{id}/role-families/preview · POST /api/engagements/{id}/role-families
Body `{"file": {…}}`: an Org Modeling unit return file (`format: "compass-return"`, `format_version` 1.x, `source_app: "org-modeling"`). Only its `role_family` findings are read (ref, title, `metrics.headcount`, and `titles` when the file has them); nothing else in the file is stored.
- **preview** returns `{"country": "Belmar", "families": [{"ref": "RF-02", "name": "Ramp handling", "headcount": 5, "titles": ["Ramp agent"], "lane": {"role_id": "…", "name": "Ramp team", "how": "family"|"name"} | null}]}` (`lane`: the lane it would update, by family code first, then by name). Applies nothing.
- **apply** body `{"file": {…}, "refs": ["RF-01", "RF-02"]}`: for each chosen family, the lane already linked to it, or the lane with its name, gets the code and the job titles as other names; otherwise a new lane named after the family is added. Turns on `lanes_from_list`. Returns `{"roles": [ … as GET roles ], "added": 2, "linked": 1}`.
- **One phrase, one lane (DECISIONS 131, cross-app scan):** a job title that is already another lane's name or other name stays with that lane: it is not added to the family's lane, and both the preview (each family's `"taken": [{"title": "Shift Supervisor", "lane": "Shift supervisor"}]`) and the result (`"taken"`, sorted by lane then title) list it. **Anchor roles (OM1):** when a family's `anchor_refs` name exactly one Compass role (`RL-n`) that the engagement's hand-off offers, the lane gets it as its `compass_role_ref`, unless it already has one; the result's `"anchored"` counts them. The audit row adds `anchored` and `taken`.
- Errors: `422` with `field: file`: "That isn't an Org Modeling return file (compass-return 1.x from org-modeling)." · "The file has no role families."; `field: refs`: "Choose at least one role family." · "RF-09 isn't in the file."; a family named like a hidden name: "Name the work, not the person." Audit "Imported role families" with the refs.

## Claude proposes the common steps (PRD §3.21, R1c; DECISIONS 120)

Optional, on demand, for a stage not yet locked. Eric ticks one to three documents of this engagement (for example two or three units' SOPs uploaded here). Claude reads only their sections marked Read (R1b) that are linked to this stage, or every section marked Read when none is linked (the whole document when no outline was saved), flowcharts included. It proposes at most 15 common steps, each with at least one verbatim quote from those passages. Every quote passes the grounding checks (§3.8: the passage was sent, the quote is in it); a step with no quote that passes is left out and counted, never shown. Names on the list of names to hide are hidden in what is sent; a proposed name that still holds one is left out. Eric may type an **industry milestone checklist** (at most 20 short names): Claude says which of them the documents mention, with a quote; the others are listed as "not mentioned in these documents" for Eric to decide. A checklist item is never turned into a step by itself, and a step's milestone is kept only when it is on Eric's list. Nothing is added to the stage until Eric chooses the steps to use. Instruction file `SP_propose` v1 (locked); every call is recorded against the job.

### GET /api/stages/{sid}/proposal
Response `200`:
```json
{"stage_id": "…",
 "documents": [{"source_id": "…", "filename": "SOP_Section_04.pdf", "sections": 4, "characters": 38200,
                "linked": true}],
 "max_documents": 3, "max_characters": 150000, "price_per_million": {"input": 5.0, "output": 25.0},
 "proposal": {"job_id": "…", "created_at": "…", "model": "…", "instructions": "SP_propose v1",
              "documents": [{"source_id": "…", "filename": "SOP_Section_04.pdf"}],
              "steps": [{"n": 1, "name": "Book truck-dock slot", "kind": "activity", "milestone": "",
                         "evidence": [{"source_id": "…", "filename": "SOP_Section_04.pdf", "segment_id": "…",
                                       "anchor": "p. 12", "quote": "Shippers book a truck dock slot"}]}],
              "checklist": [{"item": "RCS", "mentioned": true, "evidence": {…}},
                            {"item": "FOH", "mentioned": false, "evidence": null}],
              "left_out": 1, "used": [1, 2]} | null}
```
- `documents`: every document of the engagement that can be read (not an interview, read, not a policy or charter), with what would be sent for this stage: the number of sections and characters, and `linked` when at least one of its sections is linked to this stage.
- `price_per_million`: the current model's prices from the price list, or null when it has none (the screen then gives no figure).
- `proposal`: the latest proposal for the stage, or null. `used`: the step numbers already added to the stage.
- Errors: `404` "That stage doesn't exist."

### POST /api/stages/{sid}/propose → AI
Body: `{"source_ids": ["…"], "checklist": ["RCS", "FOH"]?}`. Returns `202 {"job_id": "…", "stage_id": "…"}`. The job's message on success: "Claude proposed n steps." plus " m were left out because their quotes weren't found in the documents." when any were.
- Errors:
  - `404` "That stage doesn't exist.";
  - `409 CONFLICT` "This stage is locked: its steps' codes may already be in other units and apps." · "Claude is already proposing steps for this stage.";
  - `422` with `field`: "Choose one to three documents." (`source_ids`) · "That document isn't in this engagement, or can't be read for steps." (`source_ids`) · "Nothing to read: mark at least one section Read in the chosen documents." (`source_ids`) · "The chosen sections are too long to send at once. Mark fewer sections Read, or link only this stage's sections to it." (`source_ids`) · "Keep the checklist to 20 items of up to 40 characters." (`checklist`); the API key and model errors as for a draft.
- Audit: "Asked Claude to propose common steps" with the documents and the checklist.

### POST /api/stages/{sid}/proposal/use
Body: `{"steps": [1, 3, 4]}` (the proposal's step numbers, in the order to add). Adds them at the end of the stage's common steps (name, kind and milestone; Eric edits them afterwards) and returns the spine (as `GET /engagements/{id}/spine`).
- Errors: `404` as above and "There is no proposal for this stage yet."; `409` locked as above; `422` "Choose at least one proposed step." · "A stage holds at most 15 steps: fold the rest into a step's checks, or split the stage." (`steps`).
- Audit: "Used proposed common steps" with the step numbers.

## What to read in a document (PRD §3.21, R1b; DECISIONS 119)

A document (anything but an interview transcript) is shown as its **outline**: the passages grouped by the top-level section they were read under (DECISIONS 114), in reading order, with page ranges. Nothing here calls Claude. Eric marks each section **Read** (`include`), **Reference only** (`reference`: kept as L4 detail such as permit lists or charge tables, never read for steps) or **Leave out** (`out`), and may link a read section to a stage. Until he saves an outline, the whole document is read, as before. Once saved, the next draft or refresh reads only the sections marked Read (and any section not in the saved outline, so nothing new is lost), and the draft's cost estimate counts only those.

### GET /api/sources/{sid}/outline
Response `200`:
```json
{"source_id": "…", "chosen": false,
 "sections": [{"key": "3f9c1a7e02bd", "title": "6. ONE STOP E-ACCEPTANCE", "kind": "section",
               "page_from": 12, "page_to": 15, "passages": 31, "characters": 9120,
               "flowchart": false, "suggested": "include", "use": "include", "stage_id": null}],
 "totals": {"sections": 14, "read": 14, "reference": 0, "out": 0,
            "pages": 119, "pages_read": 119, "characters": 210400, "characters_read": 210400}}
```
- `key`: a short ID of the section (12 characters, from its heading; stable when the file is read again). Never the heading itself, which may hold a name to hide.
- `title`: the heading with names on the list of names to hide replaced; "Before the first section" for the text before the first heading.
- `kind`: `front` (before the first heading), `section` (a numbered heading) or `appendix`.
- `page_from`, `page_to`: null for a file without pages (Word, text).
- `flowchart`: true when the section holds a process-flow page read box by box (PDFs read after this release), or its title names a flowchart, flow chart, process flow or workflow.
- `suggested`: what the app suggests, by fixed rules on the title: `out` for the text before the first heading and for contents, revision or amendment records, abbreviations, definitions and glossaries; `reference` for lists, tables of charges or rates, permits, codes, forms, checklists, contacts and templates; `include` otherwise.
- `use`: Eric's choice once saved; while `chosen` is false it equals `include` for every section (the whole document is read).
- Errors: `404` "That source doesn't exist. It may have been deleted."; `409 CONFLICT` "An interview is read whole: choosing sections is for documents." · "This file hasn't been read yet."

### PUT /api/sources/{sid}/outline
Body: `{"sections": [{"key": "3f9c1a7e02bd", "use": "include", "stage_id": "…"?}]}`. Saves the choices and returns the outline (as GET). Sections left out of the body keep `include`. A stage is kept only on a section marked Read. `{"sections": []}` clears the choices: the whole document is read again (`chosen: false`).
- Errors:
  - `404` as GET; `409` as GET;
  - `422` with `field`: "Choose Read, Reference only or Leave out." (`use`) · "That section isn't in this document any more. Reload the outline." (`key`) · "That stage isn't in this engagement." (`stage_id`) · "Mark at least one section Read, or clear the choices to read the whole document." (`sections`).
- Audit: "Chose sections to read" with the counts.
- Elsewhere: the draft's cost estimate (`GET /engagements/{id}/draft/estimate`) counts only the characters of sections read; passages in sections not read carry `not_read: true` and are left out of `coverage_pct`.

## Comparing countries (PRD §3.19; Eric's brief 2026-11-13; DECISIONS 98)

Optional. Nothing here is needed to use the app on its own.

### Country and reference engagement (increment 1)

- The engagement object (`GET /api/engagements`, `GET·PATCH /api/engagements/{id}`, `POST /api/engagements`) gains `country` (string, `""` when not known) and `reference_engagement_id` (string or null: the engagement of another country it started from) and `reference_engagement_name` (string, `""` when none). `compass` gains `country` (as the packet's `engagement.country` gave it, `""` for a group-wide workspace).
- `PATCH /api/engagements/{id}` accepts `country` (at most 120 characters, one line). For an engagement started from a hand-off it is refused: `409 CONFLICT` "The country comes from the Capability Compass hand-off, so it can't be changed here." (`details.field: "country"`). Audit row "Edited process scope", as for other scope fields.
- `POST /api/compass/preview`: the response gains `country`, and each pilot gains `same_process`: `[{"engagement_id", "name", "country", "process_name", "has_published": bool}]`, the engagements on this machine of the same frame and pilot in another country (a different key). Empty when none.

### Start a country from another country (increment 2)

- `POST /api/engagements` accepts `reference_engagement_id` (with or without `compass`). The new engagement copies from that engagement, for every field the request leaves out: `process_name`, `trigger`, `end_point`, `process_kpi`, `in_scope_roles`, and always its `conventions`; what the request sends wins. Lanes are the `role_names` sent (the frontend offers the reference's lane names, ticked). No source, role alias, name to hide, map or code is copied. Audit `after` adds `reference_engagement_id`. Errors: `404 NOT_FOUND` "The engagement to start from doesn't exist. It may have been deleted." (`details.field: "reference_engagement_id"`).
- `POST /api/engagements/{id}/another-country` `{"country": "Belmar", "name": "…"?, "role_ids": […]?}` → `201` the new engagement (country set, `reference_engagement_id` = `{id}`, scope card fields and conventions copied, the chosen roles' names as lanes in their order; `role_ids` null = every role). Name defaults to "<process name or name> — <country>". Errors: `404` engagement; `409 CONFLICT` "Publish a version of this engagement first: another country starts from a published map." · `422 VALIDATION` "Type the country this map will cover." (`field: country`) · "This engagement already covers Arden." (`field: country`) · "Choose roles of this engagement." (`field: role_ids`). Audit "Started this process in another country" on the new engagement.

### Comparisons (increments 3-4)

A comparison is one **reference** engagement and one **other** engagement mapping the same process (PRD §3.19 "Same process"), each read at one published version.

- `GET /api/engagements/{id}/comparison-candidates` → `[{"engagement_id", "name", "country", "process_name", "why": "same pilot VS-01" | "started from this map" | "this map started from it" | "started from the same map", "published_version_id": str | null, "published_label": str | null}]`, the same-process engagements only.
- `GET /api/engagements/{id}/comparisons` → `[{"id", "reference": Side, "other": Side, "differences": {"open", "kept", "classed", "dismissed"}}]` where the engagement is either side. `Side` = `{"engagement_id", "name", "country", "version_id", "version_label", "newer_version_label": str | null}`.
- `POST /api/comparisons` `{"reference_engagement_id", "other_engagement_id", "reference_version_id"?, "other_version_id"?}` → `201` the comparison view below (or `200` the existing one for this pair of engagements). Versions default to each engagement's latest published one. Errors: `404 NOT_FOUND` an engagement or version; `422 VALIDATION` "Choose two different engagements." · `409 CONFLICT` "<name> has no published version yet. Only published maps are compared." · "Version <label> of <name> is a draft. Only published maps are compared." · "These maps describe different processes (<VS-01 or process name> and <…>). Only maps of the same process in two countries are compared."
- `GET /api/comparisons/{cid}` → the comparison view:
```
{ "id", "rules_version": "1", "reference": Side, "other": Side, "same_process": "same pilot VS-01",
  "steps": {"reference": [Step], "other": [Step]},
  "pairs": [ { "reference_key": str | null, "other_key": str | null,
               "status": "proposed" | "suggested" | "confirmed" | "only_reference" | "only_other",
               "why": "Same words: load, plan · same lane: Load controller · same kind · same phase" } ],
  "differences": [Difference], "no_longer_found": [Difference], "counts": {...},
  "suggest_job": {"job_id", "status"} | null,
  "deviation": {"differing": 3, "steps": 11} }
```
  `deviation` (2026-11-25, PRD §3.20, DECISIONS 110-111): the other map's steps with at least one difference Eric classed or kept (any kind, a step only on that map included), of all its steps. The screen reads "3 of 11 steps (27%) run differently from Arden" beside "For scale: IATA audits find about 8% of procedures vary from the manual." The other unit's `summary.steps_differing` (Leadership, `process_summary`) is the same count over its comparisons as the other unit at that version, left out for a reference unit and until Eric has decided at least one difference.
  `pairs` are in process order: by the reference map's step, and a step only the other country has just after the step before it on its own map (DECISIONS 100). `differences` follow the same order, by the pair each belongs to; within one pair, in the rules' order (DECISIONS 103).
`same_process` names both countries so it reads right on either screen: "Belmar's map started from Arden's", "both maps started from the same map" or "same pilot VS-01" (DECISIONS 107). The candidates' `why` stays from the asking engagement's side ("started from this map", "this map started from it").
  `Step` = `{"key", "code", "label", "kind", "lane", "phase", "order"}` (names hidden with that engagement's own list). `Difference` = `{"key", "kind" (B.53), "topic" (B.52), "title", "reference_value", "other_value", "figure", "reference_key", "other_key", "status" (B.55), "code": "V1" | null, "reason_class" (B.51) | null, "reason_note", "note", "grade": Grade, "grade_reason"}` (Grade as in Shared codes and the shared grade).
- `PUT /api/comparisons/{cid}/pairs` `{"reference_key": str | null, "other_key": str | null, "decision": "confirmed" | "only_reference" | "only_other" | "clear"}` → the comparison view. Confirm needs both keys of steps on the compared versions; a key already in another decision is moved (its old decision cleared). Errors `422` "Choose a step of each map." · "That step isn't on the compared map." Audit "Paired steps across countries" / "Marked a step as only in one country" / "Cleared a step pair".
- **AI** `POST /api/comparisons/{cid}/suggest` → `202 {"job_id"}`: `CC_match` suggests pairs among the unpaired steps, existing keys only; stored as `suggested`, never applied until Eric confirms. `409` while one is running.
- `POST /api/comparisons/{cid}/refresh` → the view, moved to each engagement's latest published version; decisions follow their stable keys; a decision whose step is gone is dropped and counted in the audit row "Refreshed country comparison".
- `PUT /api/comparisons/{cid}/differences/{key}` `{"action": "class" | "keep" | "dismiss" | "reopen", "reason_class"?: B.51, "reason_note"?: str, "grade"?: "confirmed" | "indicated" | "hypothesis" | null, "note"?: str}` → the difference. `class` needs `reason_class`, and a reason line unless it is `unknown`; `dismiss` needs a note; texts one line, at most 300 characters, no name on the list of names to hide. The first `class` or `keep` gives the code `Vn` (the other engagement's, never reused); `dismiss` gives none. Errors `422` "Choose Required, Chosen, Inherited or Not known yet." · "Add one line saying why." · "Add a note saying why this isn't a real difference." · `404` "That difference isn't in this comparison." Audit "Classed country difference" / "Kept country difference" / "Dismissed country difference" / "Reopened country difference".

### Printable pages (increment 5)

- `GET /api/comparisons/{cid}/export?layout=a3|slide` → one HTML file: Summary, Who decides, How the work differs, Only in one country. Fixed templates, role names only, no quote, name, source text or file name; dismissed and open differences are left out (open ones are counted on the summary). A long list continues on further pages (at most 11 rows per A3 page, 13 per 16:9 page), headed "(1 of 2)", "(continued, 2 of 2)" (DECISIONS 101). `409 CONFLICT` when a hidden name or anything shaped like a key would be in the file. Audit "Exported country comparison".

### Return file (increment 6)

- `GET /api/versions/{vid}/compass-return`: the file name becomes `<key>_compass_return.json` / `.md`. The header gains `country` (after `engagement_key`) when the engagement has one. Findings gain `topic` (steps and discrepancies; see PRD §3.19), and a `variation` finding per coded, not-dismissed difference of comparisons where this engagement is the other country at this version: `{"ref": "V1", "kind": "variation", "title", "detail": "Types: Different role. Step S-07 (…). Reason: …", "grade", "figure", "relates_to", "source_note", "topic", "reason_class"? , "compared_with": "Arden"}`. `reason_class` is left out unless the difference was classed. Discrepancy types in `detail` are words (B.48).

Used by: Home (country on cards), New engagement dialog, Setup (Country field, "Map this process in another country"), Compare countries screen, Exports.

## Sources (PRD §4, §5.4 Sources) — phase P1

Files are stored as `data/sources/<engagement_id>/<source_id>.<ext>` (the original file name is kept for display only). Accepted formats: `.docx`, `.pdf`, `.txt`, `.vtt`, `.srt`, and since P10b R11 (2026-10-13) `.xlsx`, `.csv` and `.eml`, up to 50 MB. From phase P2 every file is **read by a background job** (PRD §4 "parsing runs as a job"): the upload answers straight away with `text_status: "pending"` and a `job_id`, and the file is read a moment later. How a file is read:
- `.vtt`, `.srt`: caption cues become speaker turns with start and end times.
- `.txt`: an interview transcript (`kind: "interview_transcript"`) is split into speaker turns (`Speaker: text` or `[mm:ss] Speaker: text`, or an Otter.ai export: the speaker and time on their own line, e.g. `Speaker 1  0:06`, the words on the lines below, the "Transcribed by https://otter.ai" footer dropped); any other `.txt` is split into paragraphs.
- `.docx`, `.pdf`: read as documents (paragraphs, headings as sections; PDF text per page, one passage per line; a process-flow diagram page — three or more separate boxed stages that don't touch like table cells — one passage per box, its lines joined and its team label in front, e.g. "RAMP TEAM: 2. LOAD THE AIRCRAFT • …", 2026-10-28); for an interview transcript the lines are then joined into speaker turns.
- `.xlsx` (R11; openpyxl, read only, the values Excel last calculated): one passage per filled row, sheet by sheet; the sheet name is the passage's `section` and the anchor is the row's cell in column A, written as Excel writes it (`Load plan!A5`, `'Shift log'!A12`). The first row whose filled cells are all text (at least two) is the header row; each row below it reads `Header: value | Header: value` (a cell under no header keeps its value only); rows above it are kept as they are. Numbers are written without a trailing `.0`, dates as `2026-03-02` (or `2026-03-02 09:14` with a time). More than 5,000 filled rows is refused ("This spreadsheet has more than 5,000 filled rows. If it is a system export, import it under System records; otherwise save only the rows that matter and upload again."); a workbook with no filled cell is refused ("The spreadsheet has no filled cells."). `.xls` and `.xlsm` are not read (save as `.xlsx`).
- `.csv` (R11; UTF-8 or Windows-1252; comma, semicolon, tab or bar): as one sheet, the anchor `row 5` (the record's number, the header row being row 1); the same header rule and limits.
- `.eml` (R11; the standard library `email`): one email, plus any email attached to it as a message. Each email gives a header passage (`From: … · To: … · Cc: … · Sent: 2026-03-03 09:14 +08:00 · Subject: …`, without a speaker) and its body as paragraph passages (plain text, else the HTML part as text), `section` "Email 1" (2, 3 … for attached emails). The sender is the `speaker_label` of their own paragraphs, so senders are mapped to roles like transcript speakers (the speaker-mapping card, without the Interviewer choice). The quoted part of a reply ("On … wrote:", "-----Original Message-----", an Outlook `From:`/`Sent:` block, `>` lines) is kept with `section` "Earlier in the thread", attributed to the sender its quote line names, or to no one when none is named. A signature (after a `-- ` line) is left out. Attachments other than emails are not read: save them and upload them as sources of their own. Every address, and every display name that looks like a person's name (the speaker-label rule; not a team such as "LC Ops Desk" or one of the engagement's roles), in the From, To, Cc, Bcc, Reply-To and Sender headers (and in quoted `From:`/`To:`/`Cc:` lines and "… wrote:" lines) is added to the engagement's redaction terms with origin `email_header` ("Tan, Wei Ming" also as "Wei Ming Tan"), so they are hidden everywhere outside the owner-only places. A file with no From, Subject or Date header is refused ("This .eml file doesn't look like an email.").
- Every passage is checked for instruction-like text (PRD §3.8 G9) and flagged `instruction_like: true`.
- Speaker labels that look like a person's name ("Priya Nair") are added to the engagement's redaction terms automatically (origin `speaker_map`, shown as "[name]" until the speaker is mapped).
- Images inside PDFs (at least 48 px) are saved to `data/images/<engagement_id>/` as **suggestions** (`status: "suggested"`, page number kept); nothing is shown on a map until Eric keeps them (P8).
- Changing a source's `kind` to or from `interview_transcript` reads a Word, PDF or text file again, unless one of its passages was corrected by hand (then the passages are kept as they are). Reading as a document removes the speaker turns and their mappings; names already on the redaction list stay hidden. When a file is read again as a transcript (for example a job run again after a restart), mappings are kept by speaker label.
- When the app starts, unfinished jobs are run again, and files still waiting to be read (for example transcripts uploaded in phase P1) are read.

### Source object
```json
{"id": "…", "engagement_id": "…", "kind": "sop", "filename": "sop_LC-07.docx",
 "format": "docx", "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
 "version_date": "2026-03-01", "owner": "Load Control", "controlled_copy": true,
 "text_status": "ready", "error": "", "segment_count": 10, "ocr_pages": [],
 "suggested_images": 0, "created_at": "…"}
```
`suggested_images`: the pictures found in the file and kept as suggestions; the copies a draft suggests on its steps aren't counted again (2026-10-29, DECISIONS 84).
`kind` is one of PRD B.1 (`interview_transcript`, `sop`, `manual`, `job_description`, `executed_artefact`, `working_spreadsheet`, `email_thread`, `other`; `working_spreadsheet` and `email_thread` since R11). Working spreadsheets and email threads are **artefacts** (criterion 92): like executed artefacts they are a trace of work as done, so they count with them for source state (`trace_contradicted`, PRD §3.7), the alignment matrix's artefact column, the practice side of Analysis A, readiness (a process document) and signal strength (Moderate without an SOP or manual). `text_status`: `pending` (being read) · `ready` · `failed` (with a plain `error`). `ocr_pages` lists PDF pages with almost no text, which will be read by OCR from phase P3. The upload response also carries `job_id` (the reading job); other responses have `job_id: null`. `filename` and `error` are shown with names hidden (G10), so a file called "Priya Nair interview.txt" is listed as "[name] interview.txt" or with the mapped role.

### POST /api/engagements/{id}/sources (multipart form)
Fields: `file` (required); `kind` (optional: guessed from the file name if missing: `.xlsx`/`.csv` → `working_spreadsheet`, `.eml` → `email_thread` (R11), `.vtt`/`.srt`/names with "transcript" or "interview" → `interview_transcript`, "sop" → `sop`, "jd"/"job description" → `job_description`, "manual" → `manual`, else `other`); `version_date` (optional, `YYYY-MM-DD`, `YYYY-MM` or `YYYY`: DECISIONS 112); `owner` (optional, up to 120 characters); `controlled_copy` (optional, `true`/`false`).
Response `201`: source object with `text_status: "pending"` and `job_id`; the file is read in the background (poll the source or `GET /api/jobs/{job_id}`).
Errors: `404` engagement; `422 VALIDATION` ("Process Map Studio reads .docx, .pdf, .txt, .vtt, .srt, .xlsx, .csv and .eml files." · "That file is larger than 50 MB." · "The file is empty." · bad kind or date). A file that can't be read is still kept with `text_status: "failed"` and a plain `error`, so Eric can see it and delete or replace it.
Used by: Sources screen (drop zone).

### GET /api/engagements/{id}/sources
Response `200`: source objects, oldest first. From P9 each source object also has `coverage_pct` (as on the passages page below: the share of its passages the current map cites, or `null`). Since 2026-11-27 (DECISIONS 114) each source object (here and on `GET /api/sources/{sid}`) also has `used_by`, the versions drafted from it as `"v0.1 (draft)"`, `"v1.0 (published)"` or `"v0.9 (earlier version)"`, oldest first (`[]` for none), and `steps_citing`, the steps of the current map (not rejected) built from a claim of it. Errors: `404`. Used by: Sources screen (registry, the warning before a delete), readiness.

### GET /api/sources/{sid} · PATCH /api/sources/{sid} · DELETE /api/sources/{sid}
GET → source object. PATCH → any of `kind`, `version_date`, `owner`, `controlled_copy` → source object. DELETE → `204`; removes the file, its passages and its suggested images. Since 2026-11-27 (DECISIONS 114) deleting a source a version was drafted from adds its file name to that version's `removed_sources` (`GET /api/versions/{vid}`) until the draft is refreshed, and its audit row's `before` gains `used_by` (the version labels). The Sources screen says beforehand which versions were drafted from the file and how many steps are built from it (`used_by`, `steps_citing`); the delete itself is never blocked.
Errors: `404` ("That source doesn't exist. It may have been deleted."); `422`.
Used by: Sources screen (registry row edits, delete, viewer header).

### GET /api/sources/{sid}/segments
Query: `page` (1-based, default 1), `page_size` (default 200, max 500), `uncited_only` (P9: `1` lists only the passages no verified claim of the current map cites, interviewer turns left out; `total` and `pages` then count those; can't be combined with `around`: `422` field `uncited_only`), `raw` (`1` only for the owner-only correction editor).
Response `200`:
```json
{"segments": [{"id": "…", "seq": 3, "anchor": "§3.1", "page": null, "section": "3 Load planning",
               "speaker_role": null, "speaker_label": null, "text": "§3.1 The Load Controller shall …",
               "cited": false, "instruction_like": false, "corrected": false,
               "question_id": null}],
 "total": 10, "page": 1, "pages": 1, "coverage_pct": null}
```
- `question_id` (2026-10-01, PRD §3.12.10 step A): for an interview transcript, once a draft has been made, the guide question each turn asks (interviewer) or answers (the SME's turns until the next matched question); matched by an explicit tag such as `[M2.2]` (any question-bank ID) or by wording similarity ≥ 0.60 against the engagement's guide (until tailored guides exist: the standard Practice template's questions); `null` before the first matched question, for free conversation before it, and for documents.
- `speaker_role`: the mapped role's name, `"Interviewer"`, or `null` when the speaker isn't mapped yet (never the label, which may be a name).
- **Names are hidden** (PRD §3.8 G10): `text` and `section` have every redaction term replaced by its replacement (the mapped role, "Interviewer" or "[name]"). With `raw=1` the text is exactly as stored and `speaker_label` is filled; this is one of the three owner-only places where names appear.
- `around=<segment_id>` (from P5): instead of `page`, return the page that holds this passage (the response's `page` says which). `404` "That passage isn't in this source." when it belongs to another source or doesn't exist.
- **Coverage (G11, P9):** the *current map* is the engagement's draft, else its latest published version. A passage is `cited` when a verified claim of the current map cites it (the map's own claims, or the claims behind its steps, which a reopened draft keeps from the version it came from). `coverage_pct` = cited passages ÷ all passages except interviewer turns, as a percentage with one decimal; `null` when there is no current map or the map wasn't made from this source (for example a source added after the draft). Errors: `404`, `422` for a bad page.
- **Other flow (2026-10-31, Eric; DECISIONS 94):** each passage also has `"other_flow": false` — `true` when the current map doesn't cite it but a claim or question of that map set aside as about another flow (`GET /versions/{vid}/outside-flow`) cites it. The response also has `"other_flow": n`, the number of such passages in the whole source (not just this page). Coverage is unchanged: these passages still count as not cited.
- **Not read (2026-12-01, R1b; DECISIONS 119):** each passage also has `"not_read": false` — `true` when it sits in a section Eric marked Reference only or Leave out (`PUT /sources/{sid}/outline`), so a draft doesn't read it. Such passages are left out of `coverage_pct` (neither cited nor counted).
Used by: Sources screen (full-width source viewer; correction editor with `raw=1`); Review detail panel (source viewer opened at a passage with `around`, P5).

### PATCH /api/segments/{segid} (correction editor, owner-only)
Request: `{"text": "…"}` — 1 to 5,000 characters. The passage is saved as typed, marked `corrected: true`, and checked again for instruction-like text.
Response `200`: the segment as with `raw=1`. Errors: `404` ("That passage doesn't exist."), `422`. Writes an audit row (without the text).

### GET /api/sources/{sid}/speakers (speaker-mapping card, owner-only)
Response `200`: one entry per speaker label, in order of first appearance:
```json
[{"label": "Interviewer", "segment_count": 1, "role_id": null, "is_interviewer": true},
 {"label": "Priya Nair", "segment_count": 8, "role_id": "…", "is_interviewer": false}]
```
Errors: `404`. A document without speakers returns `[]`; an email thread's speakers are its senders (R11).

### PUT /api/sources/{sid}/speakers (owner-only)
Request: `{"Priya Nair": "<role id>", "Interviewer": "interviewer", "Speaker 3": null}` — for each label: a role of this engagement, `"interviewer"`, or `null` to clear the mapping. Labels not sent are left as they are.
Effect: every passage of that label gets the role (or Interviewer). A label that looks like a personal name is on the redaction list, and its replacement becomes the role's name ("Interviewer", or "[name]" when cleared); if Eric removed it from the list, mapping adds it back.
Response `200`: the speakers list as for GET. Errors: `404`; `422` ("There is no speaker called … in this file." · "Choose one of this engagement's roles, or Interviewer."). Writes an audit row (counts only, no names).

## Redaction terms (PRD §4 Redaction, §3.8 G10) — phase P2

Names to hide everywhere except the three owner-only places (speaker-mapping card, redaction list, correction editor). Terms are matched as whole words, ignoring case and spacing. Confidential terms from the scope card (origin `confidential_term`) are stored in the same table but are **not** part of this list: they only restrict what is sent to web research.

### Redaction term object
```json
{"id": "…", "engagement_id": "…", "term": "Priya Nair", "replacement": "Load controller", "origin": "speaker_map"}
```
`origin`: `speaker_map` (added automatically from a name-like speaker label), `email_header` (R11: added automatically from an email's headers or quoted header lines) or `manual` (added by Eric). Mapping a speaker whose label is on the list (any origin) shows it as the mapped role.

### GET /api/engagements/{id}/redaction-terms
Response `200`: terms, oldest first. Errors: `404`.

### POST /api/engagements/{id}/redaction-terms
Request: `{"term": "Priya", "replacement": "Load controller"}` — `term` 1–120 characters, one line; `replacement` optional (up to 80 characters; empty means "[name]").
Response `201`: term (`origin: "manual"`). Errors: `404`; `409 CONFLICT` ("That name is already on the list."); `422`.

### DELETE /api/redaction-terms/{tid}
Response `204`. Errors: `404` (also for confidential terms, which are edited on the scope card). Writes an audit row.

## Interview templates (PRD v1.10 Appendix F.9, §4 Interview and sensemaking, §5.4) — phase P1

Standard templates generated deterministically (no AI, no engagement data) from `backend/app/prompts/question_bank.json`, stamped with its version. Available before any engagement exists. The question bank is Appendix F word for word (a test compares them); wording changes need the PRD to change or a logged decision.

### GET /api/templates/data-request?format=docx|md|csv (R1, 2026-10-07; PRD §3.13.2, criterion 82)
The data request template Eric sends to the system owner (IT) to ask for an event-log extract. No engagement and no AI: the same file every time, with [bracketed] placeholders for the process, scope and dates. `docx` (Word, editable), `md` (`text/markdown; charset=utf-8`): 1 purpose in plain words ("to measure volumes and waiting times in [process]; no individual performance analysis"); 2 process scope with the start and end events; 3 the date window (3–6 months recommended, at least 4 weeks); 4 the column table (B.40: case_id, activity, timestamp, end_timestamp, resource, role, system, case attributes) marking the required ones, with one sample row; 5 privacy requirements (role rather than user IDs; user IDs, if any, converted to roles on import and discarded; no free-text comments; no customer personal data); 6 format (CSV UTF-8 or Excel, one file per system); 7 data owner approval (name, role, date ☐) and the retention promise ("stored only on the analyst's computer and deleted with the engagement"). `csv` (`text/csv; charset=utf-8`): the header row only, `case_id,activity,timestamp,end_timestamp,resource,role,system`, ready to fill. Filenames `data-request-template.docx|md` and `data-request-header.csv`. Errors: `422` for another format. Used by: System records screen (R7).

### GET /api/templates/interview/plans
What the home screen and the Interview screen show for each template (added 2026-09-30 so the screens never hold their own copy of the minute plans).
Response `200`: `[{"type": "landscape" | "practice" | "follow_up", "title": "Landscape", "minutes": 60, "who": "…", "purpose": "…", "plan": [{"label": "Opener and framing", "minutes": 3}, …], "question_count": 16, "bank_version": "1.0"}]` in the order Landscape, Practice, Follow-up. Minute plans sum to 60 / 60 / 30.

### GET /api/templates/interview?type=landscape|practice|follow_up&format=docx|md
The template file. `docx`: Word (`application/vnd.openxmlformats-officedocument.wordprocessingml.document`, made with python-docx, editable); `md`: Markdown (`text/markdown; charset=utf-8`). Both carry the same content in the F.9 layout: 1 title with the question-bank version; 2 header table to fill in (Engagement / process · Interviewee role · Stakeholder group · Date · Interviewer · Referred by (role) · Recording consent ☐); 3 [RECORD THE SESSION] and the F.3 opener with [bracketed] placeholders; 4 the minute plan; 5 interviewer principles (F.1); 6 one table per movement or plan section: ID · Question · Probes · Minutes · Notes (story sections repeat the signifier questions under each story); 7 coverage checklist with tick boxes; 8 close and next steps; 9 the question-ID footer ("Say or note the question ID (e.g. [M2.2]) when you ask it …"), on every page in Word and at the end in Markdown.
- Minutes per question are the plan section's minutes shared in half minutes, core questions (never dropped, F.8 rule 6) counting double, so each section adds up exactly; a story's minutes include its signifier questions (their rows say "in story").
- `Content-Disposition: attachment; filename="interview-template-practice.docx"` (or `.md`; `landscape`, `follow-up`).
Errors: `422 VALIDATION` ("Choose landscape, practice or follow_up." · "Choose docx or md."). No personal names, no SOP claims before M6, no banned words (tests).

## Interviewee profiles (PRD §4 Interview and sensemaking, §3.12.8, Appendix F.8 rule 1) — phase P4c (2026-10-05, C5a)

Who a tailored interview guide is for: a role, function or stakeholder group, never a person (constraint 10). The generator (C5b) picks the interview type and fills the opener's brackets from it.

### Profile object
```json
{"id": "…", "engagement_id": "…", "role_id": "…" | null, "role_name": "Load controller" | "",
 "stakeholder_group": "Ramp", "interview_type": "landscape" | "practice" | "follow_up",
 "referred_by_role": "Ramp duty manager", "previous_profile_id": "…" | null, "created_at": "…"}
```

### POST /api/engagements/{id}/profiles · GET /api/engagements/{id}/profiles
POST request: `{"role_id", "stakeholder_group", "interview_type", "referred_by_role", "previous_profile_id"}` — `interview_type` required (B.38); `role_id` one of the engagement's roles or `null`; `stakeholder_group` and `referred_by_role` up to 120 characters on one line; a role or a stakeholder group is required ("Say whose interview this is: choose a role or name the stakeholder group."); `previous_profile_id` another profile of this engagement or `null` (the earlier session a follow-up builds on). No text may contain a name on the hidden-names list ("…contains a name from your list of names to hide. Use the role instead."). Response `201`: profile, and an audit row "Added interviewee profile". GET response `200`: the engagement's profiles, oldest first.
Errors: `404` (engagement), `422` naming the field (`details.field`).

### PATCH /api/profiles/{pid}
Any of the POST fields; the same rules (a profile can't name itself as its previous session). Response `200`: profile; audit row "Edited interviewee profile" with the changed fields. Errors `404`, `422`.
Used by: Interview screen, Guides tab (C5a).

## Tailored interview guides (PRD §4 Interview and sensemaking, §3.12.8, Appendix F.8–F.9, criterion 80) — 2026-10-06, G1

A guide for one interviewee profile, in the same F.9 layout as the standard templates, exported to Word and Markdown. G1 builds it **deterministically** (no AI) from the question bank, the profile and the engagement: the parts of the F.8 tailoring rules that need no AI. Wording from the bank is never changed; filled-in brackets and added probes are the only differences from the standard template. The AI tailoring (`IG_generate`: role modules, reworded probes) comes with P4c C5b and will make the POST a background job.

### Guide object
```json
{"id": "…", "engagement_id": "…", "profile_id": "…", "interview_type": "practice",
 "version": 2, "edited": false, "created_at": "…",
 "document": {"kind": "practice", "title": "Practice interview guide: Ramp agent · Ramp", "stamp": "…",
              "header_fields": ["Engagement / process", …], "header_values": {"Engagement / process": "Load control", …},
              "record": "…", "opener": ["…"], … the InterviewDocument of the templates …}}
```
Each question row of `document.tables[].rows[]`: `{"id", "lead_in", "wording", "note", "probes", "minutes", "signifier", "movement", "targets", "priority", "held_back"}` (C5b-1, F.8 rule 9): `movement`, `targets` (what the question is for: the bank's targets, or its translation for the F-series and the framing line) and `priority` (`core` · `standard`) come from the bank and are not printed in the files; `held_back` holds the SOP-derived probes of M6.5 (rule 5), printed after the bank's probes and shown by the editor as "held back to avoid anchoring the SME". Rows the interviewer fills in have an empty `id`.

### POST /api/engagements/{id}/interview-guide
Request: `{"profile_id": "…"}`. Since C5b (2026-10-06) a background job (was a synchronous `201` in G1): response `202` `{"job_id": "…", "profile_id": "…"}`; follow it with `GET /api/jobs/{job_id}` (type `interview_guide`, stages `gather` "Reading the scope, roles and map" · `generate` "Drafting role-module questions" · `check` "Checking every question" · `save` "Saving the guide"; `usage` like the gap-analysis jobs). When it is `done` the new version (1, 2, …) is what `GET …/interview-guide?profile_id=` returns and the job `message` says what was made. What is filled in (F.8):
- **Rule 1** the interview type is the profile's; title "<Type> interview guide: <role · group>".
- **Rule 2** header values: Engagement / process (process name), Interviewee role, Stakeholder group, Referred by (role); Date, Interviewer and Recording consent stay blank. Opener brackets: `[end-to-end scope …]` → "<process> process, from <trigger> to <end point>" (the opener already says "the"), `[business]` → the engagement name, `[area]` → the stakeholder group (else the role), `[referrer role]` → Referred by; a bracket with nothing to fill stays as it is.
- **Rule 3** (Landscape, AI, `IG_generate`): the role-module rows get 3–5 questions for the interviewee's stakeholder group (else role), each based on L3, L4 or L5 and naming that group's interfaces from the scope card, the roles and the latest map's handoffs (names hidden before sending). Each is checked by the app: based on L3–L5; one line ending with "?"; 1–3 one-line probes; no banned (blaming) word, no claim about what the documents say, no name on the hidden-names list (wording and probes); no repeats. Kept questions get IDs `RM1`… in order, the targets of the L-question they are based on, movement `L`, priority `standard`, and the module's 8 minutes shared among them (the plan still sums to 60). Fewer than four kept → the rest stay blank rows. No key, Anthropic unreachable, an answer in the wrong format twice, or no question passing → the rows stay blank and `document.generation_note` says why in plain words; the guide is still made (the job is `done`). Nothing else in the guide comes from the AI.
- **Rule 5** (Practice): M6.5 gets one probe per step of the engagement's latest map that only the documents describe ("The procedure mentions “<step>”. Where does that happen in practice?"), at most five, in process order, in the row's `held_back` list; none before a draft exists. They appear only in M6 (no SOP claims before M6).
- **Rule 7** (Follow-up; criterion 68, changed in C5d 2026-10-06): the blank reflective-probe rows are filled taking one question in turn from each of four lists, until the rows are full: the latest map's F2 probes (the SME's own words), its coverage report's follow-up questions for thin or missing dimensions (their bank ID and wording; the step they are about, if any, as the row's note "about <step>"), its open validation questions (F6), its "not described" questions (F5) and its lane-boundary findings (F4 or F1, C8), each list in its own order; an empty list is skipped; `[topics]` in the opener → the dimensions the latest map's coverage report shows as covered, when the profile names an earlier interview (profiles are not linked to sources, so the map's report stands for what earlier interviews covered).
- **Rule 8**: nothing with a banned (blaming) word or a name on the hidden-names list is filled in (left as the bracket or the blank row). Minutes and question IDs are those of the standard template (rule 6, F.9 plan).
Audit row "Made interview guide" (after: profile_id, version, interview_type, role_module: `drafted` · `left blank` · `not asked`). Errors on the POST: `404` (engagement), `422` (`details.field: "profile_id"`, a profile of another engagement or none). A failed job (`status: failed`, `error` in plain words) makes no version.

### GET /api/engagements/{id}/interview-guides
Each interviewee's latest guide, without its content (the Interviewees list, G2): `[{"id", "profile_id", "interview_type", "version", "created_at"}]`, in the order the guides were first made. `404` (engagement).

### GET /api/engagements/{id}/interview-guide?profile_id=
The latest version. `404` "No guide yet for this interviewee." when none.

### PATCH /api/engagements/{id}/interview-guide?profile_id= (C5c, 2026-10-06)
Eric's edits to the latest version, saved in place (`edited: true`; "Make new version" later starts again from the template and keeps this one as it is). Request: every section in order with every row in order, each row `{"id", "wording", "probes", "held_back"}`:
```json
{"tables": [{"label": "M0 — Framing", "rows": [{"id": "M0.1", "wording": "…", "probes": [], "held_back": []}, …]}, …]}
```
Rules (the first problem is refused with `422` naming the field, e.g. `details.field: "tables[3].rows[2].wording"`):
- Sections and rows can't be added, moved or removed (`tables`); minutes are not editable, so the minute plan still sums to the type's total.
- A question keeps its ID (`…id`) and can't be emptied (`…wording`), except Eric's own questions.
- A blank row with wording becomes Eric's own question `E1`, `E2`, … (no targets); emptying an own question makes the row blank again.
- One line each: wording up to 300 characters, at most 5 probes of up to 200; `held_back` only on rows that had held-back probes (M6.5).
- No banned (blaming) word; no name on the hidden-names list; no claim about what the documents say before M6 in a Practice guide or anywhere in a Landscape guide (a Follow-up may).
Response `200`: the guide. Audit row "Edited interview guide" (after: version, the IDs of the questions changed); nothing changed → no row. Errors `404` (engagement, or no guide yet).

### GET /api/engagements/{id}/interview-guide/export?profile_id=&format=docx|md
The latest version as a file (`document.generation_note` is not printed), in the F.9 layout (Word made with python-docx, or Markdown), the same renderer as the templates: the header table shows the filled-in values. `Content-Disposition: attachment; filename="interview-guide-practice-ramp-agent.docx"`. Errors `404` (no guide), `422` ("Choose docx or md.").
Used by: Interview screen, Interviewees: **Make guide**, then **Download Word** / **Download Markdown** (G2).

## System records: event logs (PRD §4 System records, §3.13.3, criteria 83 and 84, constraint 24) — phase P10b (2026-10-07, R3)

Importing a system's event-log extract, deterministic and without AI. The uploaded file is **held in memory only**, never written to disk or the database, until it is imported or deleted, because it may carry user IDs: the import turns them into roles and then forgets them (constraint 24). If the app restarts before the import, the file is gone and Eric uploads it again (`409 FILE_NOT_HELD`). A CSV file (UTF-8; comma, semicolon, tab or bar) or, since R11 (2026-10-13), an Excel workbook (.xlsx, recognised by its content, read in memory with openpyxl through defusedxml): its **first sheet**, the first filled row as the header (empty header cells at the end left out), each later filled row a record; date cells are written as `2026-03-02 09:14:00` (the log's time zone applies as for CSV), whole numbers without `.0`. Other sheets are not read.

### Log object
```json
{"id": "…", "engagement_id": "…", "name": "DCS extract", "system": "DCS",
 "timezone": "Asia/Singapore", "window_start": "2026-03-02" | null, "window_end": "2026-04-26" | null,
 "status": "uploaded" | "mapped" | "imported" | "failed",
 "column_map": {"case_id": "case_id", "Region": "case_attribute", "Comment": null},
 "timestamp_format": "%Y-%m-%d %H:%M:%S" | null, "file_held": true,
 "resources": [{"value": "LC07", "events": 152, "suggested_role_id": "…" | null}],
 "role_map": {"LC07": "…" | null},
 "validation_report": {…} | null,
 "approved_by_role": "", "approved_at": null, "created_at": "…"}
```
- `column_map`: every header of the file, in file order → a B.40 field or `null` (left out). Each field other than `case_attribute` at most once.
- `timestamp_format`: Eric's correction, or `null` to use the detected format (named in the report).
- `resources` and `role_map` come from memory and exist only while the file is held (empty otherwise, always empty once imported). `suggested_role_id`: the engagement role named most often for that user ID in the file's role column, else a role whose name is the value itself, else `null`. `role_map` values: a role ID or `null` (Unknown role).
- `validation_report` (§3.13.3 step 4): `{rows_read, rows_kept, cases, activities, date_from, date_to (UTC), dropped: {unparseable_time, missing_case_or_activity, duplicate}, dropped_share, single_event_cases, outside_window, unknown_role_events, timestamp_format, missing_columns, refused, refusal}`. A preview while mapping, the final report after the import. Counts only: never a row, a case's events or a user ID. A role column value that is not an engagement role or alias (matched ignoring case) is passed over for the role Eric gave that user ID, if any; otherwise the event has an unknown role.
- The upload is kept in memory by the web layer too (no temporary file, whatever its size).
- `status`: `uploaded` (suggested column map) → `mapped` (Eric confirmed it) → `imported`; `failed` when the import job could not finish (the file is then gone; upload again).

### POST /api/engagements/{id}/event-logs (multipart: file, name, system, timezone, window_start, window_end)
`name` required, `system` optional (each one line, up to 120 characters); `timezone` an IANA name, default `Asia/Singapore` (the Settings Regional default comes with R10); window dates `YYYY-MM-DD` or empty, start not after end. Response `201`: log (`uploaded`) with the suggested column map, the user IDs with suggested roles, and the preview report. Audit row "Uploaded system log" (name and system only).
Errors: `404` (engagement); `422` naming the field: "Give the log a name.", "The file is empty.", "The file is larger than 100 MB.", "The file has no header row.", "The Excel file could not be opened. Save it again as .xlsx, or as CSV, and upload it again.", "Two columns have the same name: Status. Rename one and upload again.", "Choose a time zone from the list, for example Asia/Singapore.", "Use a date like 2026-03-02.", "The window starts after it ends.".

### GET /api/engagements/{id}/event-logs
`200`: the engagement's logs, oldest first. Errors `404`.

### GET /api/event-logs/{lid} · DELETE /api/event-logs/{lid}
GET `200`: log. DELETE `204`: removes the log, its events (and, later, its metrics and alignment) and the held file; audit row "Deleted system log". Errors `404`.

### PUT /api/event-logs/{lid}/column-map
`{"columns": {header: field | null}, "timestamp_format": null | "%d/%m/%Y %H:%M", "timezone": "Asia/Singapore"}` (`timezone` optional since R7: the wizard's time-zone step; left out, the log keeps its own). Every header of the file exactly once; fields are B.40; a field other than `case_attribute` used twice is refused ("Each field can be used for one column only: timestamp."). Response `200`: log, status `mapped`, with a new preview report (which may say the import would be refused, and why). Audit row "Confirmed column map".
Errors: `404`; `409 ALREADY_IMPORTED`; `409 FILE_NOT_HELD`; `409 IMPORT_RUNNING` while its import job runs; `422` naming `columns` or `timestamp_format` ("Choose a date format from the list.").

### PUT /api/event-logs/{lid}/role-map
`{"roles": {user ID: role_id | null}}`: the file's user IDs only (others refused), each to one of the engagement's roles or `null` (Unknown role). Held in memory with the file; never saved. Response `200`: log with a new preview report (`unknown_role_events`). Errors as for the column map (`422` names `roles`: "Choose one of this engagement's roles.", "That user ID isn't in the file.").

### POST /api/event-logs/{lid}/import (job)
`{"approved_by_role": "Head of ground operations", "confirm_approval": true}`. Response `202`: `{"job_id": "…", "log_id": "…"}`. The job (`event_log_import`) reads the held file with the confirmed maps, writes the events (case, activity, start, end, role, case attributes: never a user ID), stores the final report, works out and stores the metrics (below), sets the log `imported` with `approved_by_role` and `approved_at`, then forgets the file and the role map. Audit row "Imported system log" (counts and the approver's role). If the file has gone (restart) the job fails in plain words and the log becomes `failed`.
**Progress (R12, 2026-10-13; criterion 94):** the job reports its `stage`, `progress` (0–1) and `message` as it goes, each saved on its own so `GET /api/jobs/{id}` answers throughout: `reading` (0.05, "Reading the extract and turning user IDs into roles."), `figures` (0.25, "Working out the figures from 500,000 events."), then `saving` after each batch of 25,000 events (0.35 to 0.95, "Saving events: 250,000 of 500,000."); done: progress 1.0 and "Imported 500,000 events from 100,000 cases.". The log becomes `imported` only in the last step, so a log is never shown half imported; if the job fails part-way, the events and figures saved so far are removed and the log is `failed`. Start reuses the report worked out at the last step (the file is not read again unless the column map, date format, time zone, window, user-ID roles or the engagement's roles changed). A 500,000-event log imports in well under a minute on the build machine and every metric endpoint then meets p95 < 200 ms (`tests/latency/test_large_import.py`).
Errors, checked in this order: `404`; `409 ALREADY_IMPORTED`; `409 FILE_NOT_HELD`; `409 IMPORT_RUNNING`; `409 APPROVAL_REQUIRED` without `confirm_approval: true` or without an approver's role ("Tick that the data owner approved this extract for this purpose, and give the approver's role."); `422` (field `approved_by_role`) when the role is longer than 120 characters or contains a name on the hidden-names list; `409 COLUMN_MAP_NOT_CONFIRMED` while the log is `uploaded`; `422` (field `roles`) when a user ID has neither a role nor Unknown role ("Choose a role or Unknown role for every user ID (3 left)."); `422 IMPORT_REFUSED` with the report's refusal when required columns are missing, there are no rows, or more than 20% of rows were dropped.
Used by: System records screen (R7).

### GET /api/event-logs/{lid}/metrics?scope=activity|transition|case|variant|role (R4, 2026-10-07; PRD §3.13.5, criteria 85 and 94)
The log's metrics, worked out once by the import job (§3.13.3 step 6) and stored; this endpoint only reads them. Deterministic formulas, no AI. Times in minutes (one decimal); median and 90th percentile (linear interpolation between the closest ranks); months are the log's own calendar months (its time zone).
Response `200`: `{"log_id", "scope", "minimum_cases": 5, "groups": [{"key", "label", "case_count", "metrics": {…}}], "too_few": 2}`. A group based on fewer than 5 cases is never returned, only counted in `too_few` (the screen says "too few cases to show"); a month with fewer than 5 cases is left out of `months` and counted in `months_too_few`. Role-level only: no metric ever names a person (constraint 24).
- `activity` (by events, most first): `{activity, events, cases, cases_per_week, cases_per_month, months: [{month: "2026-03", events, cases}], months_too_few, work: spread | null, wait_before: spread | null, basis, rework_cases, rework_share}`. `work` = end − start (only when the log has end times); `wait_before` = this start − the previous event's end in the case (or − its start without end times). `cases_per_week` = cases ÷ the whole weeks from the log's first to last day; `cases_per_month` = that × 52 ÷ 12. `basis`: `"wait"` with end times, `"not_separable"` without ("working and waiting (not separable)").
- `transition` (consecutive events A → B in a case; most frequent first): `{from_activity, to_activity, count, cases, elapsed: spread, basis, handoffs}`; `elapsed` = B start − A end (or − A start); `handoffs` = how many of these moves changed role (both roles known).
- `case` (one group, key `all`): `{cases, events, activities, date_from, date_to, weeks, cycle_time: spread, basis, rework_cases, rework_share, handoffs, handoffs_per_case, variants, exception_share}`; cycle time = first event start to last event end (or start); rework = cases where any activity occurs more than once; exception share = cases not following the most common variant.
- `variant` (top 10, most common first; key = rank): `{rank, activities: [...], cases, share, cumulative_share}` (shares of all cases).
- `role` (by events; key and label = the role name, or "Unknown role"): `{role, events, cases, activities: [...], work: spread | null}`.
- `spread`: `{median_min, p90_min, n}`.
Errors: `404` (log); `409 NOT_IMPORTED` ("Import the log first: its figures are worked out during the import."); `422` ("Choose activity, transition, case, variant or role.").

### Case-key maps: linking two logs (R11c, 2026-10-13; PRD §3.13.1, §4)
When two systems give the same case different IDs (a flight number in one, a turnaround reference in the other), a case-key map links their imported logs. Without one, each log is analysed on its own; with one, the app also works out the **end-to-end time across both systems** for the linked cases. Deterministic, no AI. Case IDs identify work items, not people; the map stores only the two IDs per pair.

A map object (one per linked pair of logs):
```json
{"from_log_id": "…", "from_log_name": "DCS extract", "to_log_id": "…", "to_log_name": "Ramp log",
 "pairs": 200, "from_found": 200, "to_found": 198, "linked_cases": 198,
 "end_to_end": {"median_min": 104.2, "p90_min": 131.0, "n": 198} | null,
 "basis": "wait" | "not_separable", "minimum_cases": 5, "created_at": "…"}
```
- `pairs`: distinct pairs in the file; `from_found` / `to_found`: pairs whose ID is a case of that log; `linked_cases`: pairs found in both.
- `end_to_end` (measured): per linked case, from the earliest event start in either log to the latest event end (or start) in either log, in minutes; median and 90th percentile as for the metrics. `null` when fewer than 5 cases are linked (never shown for fewer, constraint 24). `basis`: `"wait"` when both logs have end times, else `"not_separable"`.

#### POST /api/engagements/{id}/case-key-maps (multipart: file, from_log_id, to_log_id)
The file: CSV or .xlsx (first sheet), read in memory like a log extract. Its first row is the header (any names); the **first column** holds the first log's case IDs and the **second column** the second log's. Other columns are ignored and never stored; rows with either ID empty are left out, and repeated pairs count once. Both logs must be **imported** logs of this engagement and different. A new file for the same two logs (in either order) replaces the earlier map. Response `201`: the map object. Audit row "Linked system logs" (the two log names and the counts; no case ID).
Errors: `404` (engagement); `422` naming the field: (`from_log_id`/`to_log_id`) "Choose two different imported logs of this engagement."; (`file`) "The file is empty.", "The file is larger than 100 MB.", "The Excel file could not be opened. Save it again as .xlsx, or as CSV, and upload it again.", "The file needs two columns: the first log's case IDs, then the second log's.", "Give the two columns different names, for example DCS case and Ramp case.", "The file has no pairs of case IDs.".

#### GET /api/engagements/{id}/case-key-maps
`200`: the engagement's maps, oldest first. Errors `404`.

#### DELETE /api/engagements/{id}/case-key-maps?from_log_id=…&to_log_id=…
`204`: removes the map between the two logs (in either order). Audit row "Removed case-key map". Errors `404` ("Those two logs aren't linked."). Deleting a log removes its maps.

Used by: System records screen, **Linked logs** card (shown once two logs are imported).

### Alignment of log activities to map steps (R5a, 2026-10-07; PRD §3.13.4, criterion 86)
Matches the activities an imported log records to the steps of the engagement's current map (the draft, or else the latest published version). Nothing is applied until Eric confirms: the app's own matches and Claude's are only proposals, and only confirmed rows are used by the map (R5b).

#### Alignment object
```json
{"log_id": "…", "version_id": "…",
 "rows": [{"activity": "Plan created", "element_id": "…", "element_label": "Draft load plan",
           "status": "proposed", "confirmed": false, "proposed_by": "app",
           "reason": "Same words: plan. Same role: Load controller.", "events": 200, "cases": 200}],
 "summary": {"activities": 7, "matched": 6, "hidden_work": 1, "no_system_record": 5, "waiting": 12}}
```
- One row per log activity (in the log's order of volume), then one row per step that no activity is matched to, in map order (`activity: ""`, `events` and `cases` 0).
- `status` (B.43): `proposed` or `confirmed` (activity → step); `hidden_work` (an activity with no step: a *hidden work* candidate); `no_system_record` (a step with no activity: *offline / not recorded*). `confirmed` tells a decision from a proposal.
- `proposed_by`: `app` (the deterministic pass, worked out on every read and never stored), `claude` (a stored suggestion from the AI pass) or `eric` (confirmed). Several activities may be matched to one step (for example a revision activity as rework into the step it repeats); an activity is matched to at most one step.
- The deterministic pass compares words (lower case, simple word endings removed, small words ignored) between the activity name and each step's label and the SME terms linked to that step in the glossary, and adds weight when the activity's most frequent role is the step's lane role. The best step is proposed when the match is strong enough (shared words over the shorter name, plus 0.25 for the same role, more than 0.5); otherwise the activity is proposed as hidden work. `reason` says which words and role matched.
- `summary.waiting`: rows still waiting for Eric's decision.
- Confirmed rows survive a new map version: they are matched to the new version's steps by the step's stable key; a confirmed row whose step no longer exists drops back to a proposal.

#### GET /api/event-logs/{lid}/alignment
`200`: alignment. Errors: `404` (log); `409 NOT_IMPORTED`; `409 NO_MAP` ("Draft the map first: the log's activities are matched to its steps.").

#### PUT /api/event-logs/{lid}/alignment
`{"rows": [{"activity": "Plan created", "element_id": "…", "status": "confirmed"}, {"activity": "Manual weight override", "element_id": null, "status": "hidden_work"}, {"activity": "", "element_id": "…", "status": "no_system_record"}]}`: Eric's decisions, each replacing any earlier decision or suggestion for that activity (or, for `no_system_record`, that step). `confirmed` needs an activity of the log and a step of the current map; `hidden_work` an activity and no step; `no_system_record` a step and no activity. A step can't be both matched and marked as having no system record ("Issue load sheet has a system record: Load sheet issued is matched to it."). Response `200`: alignment. Audit row "Confirmed system alignment" (the decisions as activity → step label). Errors: as GET, plus `422` naming `rows` ("That activity isn't in the log.", "Choose a step of the current map.", "Choose confirmed, hidden_work or no_system_record.").

#### POST /api/event-logs/{lid}/alignment/suggest (AI job)
Claude's pass (`SR_align`) for the activities the deterministic pass could not match and Eric hasn't decided. Claude sees only those activity names (with volumes and their most frequent role), the current map's steps (stable key, label, kind, lane role) and the glossary terms, names on the hidden-names list replaced; no events, no case IDs, no figures per person. Each suggestion must name an activity that was sent and a step that exists, with a reason; any other is left out (counted in the job message, never shown). Kept suggestions are stored as `proposed_by: "claude"` proposals, replacing earlier ones for those activities; confirmed rows are never touched. Response `202`: `{"job_id", "log_id"}`; the job (`event_log_alignment`) ends with a message such as "Claude suggested 1 match. 1 suggestion was left out: it named an activity or step that isn't in the log or on the map.". AI usage is shown on the job like the gap analyses.
Errors: `404`; `409 NOT_IMPORTED`; `409 NO_MAP`; `409 NOTHING_TO_SUGGEST` ("Every activity already has a match or a decision."); the job fails in plain words without a key, when Anthropic is busy or after a format failure (nothing saved).
Used by: System records screen (R7).

### System trace on the map (R5b, 2026-10-07; PRD §3.13.4, §3.12.7, Appendix E tier 2, criterion 87)
What Eric's **confirmed** alignment rows (any imported log of the engagement) do to a map. Deterministic, no AI. A draft reflects the current confirmed alignment every time it is read; publishing freezes what the draft showed into the published version (stored), so a published version never changes afterwards. Unconfirmed proposals and Claude's suggestions never change a map. A step with no system record is the system being **silent**: it never contradicts anything (constraint 4).
- **Edges** (`GET /versions/{vid}/graph` and everything built on it: layout, lint, exports): a line from step A to step B, both matched, gets `sequence_basis: "system_trace"` (B.34, now the strongest basis) when the log records an activity of A directly followed by an activity of B in at least 5 cases, and in more cases than the reverse.
- **Contradiction:** when the log records B directly followed by A in at least 5 cases and more often than A followed by B, the line's order is contradicted: B's `source_state` becomes `trace_contradicted` (when it had any support) and `sequence` is added to its `divergence_types`; the line keeps its own basis.
- **Corroboration:** a matched step recorded in at least 5 cases is supported by the trace layer: `practiced_only` and `documented_only` become `corroborated` (the trace confirms the account). Other states are unchanged.

#### GET /api/versions/{vid}/system-traces
The system-trace evidence of a version's steps (no quotes: a trace is figures, not words). `200`: `[{"element_id", "label", "stance": "supports" | "contradicts", "log_id", "log_name", "system", "window_start", "window_end", "cases", "events", "cases_per_week", "rework_cases", "rework_share", "activities": [{"activity", "cases", "events", "work": spread | null, "wait_before": spread | null, "basis"}], "note"}]`, one item per step and log, in map order. Only steps recorded in at least 5 cases are listed. `cases` = cases with any activity matched to the step; `rework_cases` = cases where those activities occur more than once (on A.11, Draft load plan: `Plan created` then `Plan revised`, 40 cases, 20%); `note` gives a contradiction in words ("The system records Special loads OK? before Draft load plan in 6 cases."). Errors `404`.
Used by: panel section 4e and the Volume and wait lens (R8).
- **Step summary (R8, 2026-10-08; added fields, older frozen items read them as empty):** `"cases_per_month"` (cases per week × 52 ÷ 12), `"main_activity"` (the step's activity in the most cases), `"work"` and `"wait_before"` (that activity's spreads, or `null`), `"basis"` (its time basis), `"variants"` (how many of the log's top variants, each of at least 5 cases, pass through any of the step's activities) and `"variant_share"` (the share of all cases those variants hold). The Volume and wait lens reads `cases_per_month` and `wait_before.median_min`; panel 4e reads them all and sets the step's stated times (SME, documented) beside the measured median work.

#### GET /api/versions/{vid}/system-variants (R8, 2026-10-08; PRD §5.6 Variants tab, §3.13.4, criterion 89)
The system's variants of each imported log, read through Eric's **confirmed** matches and compared with the version's As done and As documented paths; and each log's hidden work. Deterministic, no AI, figures from the stored metrics only (top 10 variants, each of at least 5 cases). Advisory: nothing here changes the map. Worked out on every read, for drafts and published versions alike (the comparison uses the version's own steps, matched by stable key).
`200`:
```json
{"logs": [{"log_id": "…", "log_name": "DCS extract", "cases": 200, "too_few": 0,
           "variants": [{"rank": 1, "cases": 141, "share": 0.705, "cumulative_share": 0.705,
                         "path": [{"activity": "Plan created", "element_id": "…", "label": "Draft load plan", "status": "matched"},
                                  {"activity": "Manual weight override", "element_id": null, "label": "", "status": "hidden_work"}],
                         "views": {"done": {"fits": true, "notes": []},
                                   "documented": {"fits": false, "notes": ["Busy wave? isn't in the As documented view."]}}}],
           "hidden_work": [{"activity": "Manual weight override", "cases": 23, "share": 0.115, "role_id": "…" | null,
                            "after_element_id": "…" | null, "after_label": "Deviation in limits?",
                            "before_element_id": "…" | null, "before_label": "Issue load sheet"}]}],
 "too_few_steps": ["…"]}
```
- `path`: the variant's activities in order; `status` `matched` (Eric confirmed a step), `hidden_work` (confirmed as no step) or `not_matched` (no decision yet).
- `views.<view>.fits` is true when every matched step is in that view and, for each two steps one after the other on the path (a step repeated straight after itself counts once), the view's lines lead from the first to the second. `notes` say in words what doesn't fit: "X isn't in the As done view.", "The As done view has no way from X to Y.", "Z is hidden work: no step on the map.", "Z isn't matched to a step yet.". A variant with no matched step has `fits: false` and the note "No activity of this variant is matched to a step yet.".
- `hidden_work`: the activities Eric confirmed as hidden work that are recorded in at least 5 cases, with the share of the log's cases, the engagement role that records it most (`role_id`, from the import's role mapping), and the matched steps it most often directly follows and precedes. Used to fill in **Add as step**.
- `too_few_steps`: steps with a confirmed match recorded in fewer than 5 cases in every log (the lens says "too few cases"; no figure is given).
Errors `404`. Used by: the Variants tab and the Volume and wait lens (R8).

## Step disposition (PRD §3.15, criterion 91, constraint 7) — phase P10b (2026-10-08, R9a)

Every step gets a disposition (B.41): `delete` (Delete) · `automate_rules` (Automate (rules)) · `ai_assisted` (AI-assisted) · `human_approves` (Human approves) · `keep_human` (Keep human). The app **suggests** one deterministically, with its reason, every time it is read (no AI; nothing stored); Eric **chooses** (drafts only), and his choice is kept: it is copied when a version is reopened and carried to the redrafted step when a draft is refreshed (like a confirmed work type). Dispositions feed the value calculator (R9b), the AI-flag register, the leadership Recommendation panel and the Master Process Map (R10).

**Suggestion rules**, the first that applies:
1. **Delete** — a kept gap finding on the step (not dismissed) of type `dead_control_candidate` or with gap class `obsolete_rule` ("Gap finding: <title>."); or a documented-only decision or approval that Eric confirmed has no system record in an imported log and that has no KPI and no constraint (no stated purpose): "The documents describe it, no interview mentions it, the <log> log has no record of it and no purpose is stated."
2. **Keep human** — work type complex or chaotic ("<Complex> work: it needs human judgment."); or knowledge risk High with heuristics or experience at least half of its know-how items ("High knowledge risk, mostly heuristics and experience.").
3. **Human approves** — an approval ("An approval: a person authorises it."); or a step with a risk flag ("Carries a <financial> risk: a person authorises it.").
4. **AI-assisted** — work type complicated ("Complicated work: an AI agent can prepare it with expert oversight."); or a clear activity whose AI flag reads its input (component `perception`: "Clear work that needs documents read: …").
5. **Automate (rules)** — work type clear and, for a decision, rule-based ("Clear, rule-based work.").
6. Otherwise **Keep human** ("Work type not confirmed yet: kept human until it is.").
For AI-assisted and Automate the reason adds " Needs a complete AI flag before you can choose it." when the step has none (L10).

### GET /api/versions/{vid}/dispositions
`200`: one row per step (start and end left out; rejected steps too) in map order:
```json
[{"element_id": "…", "label": "Approve load plan", "kind": "approval", "suggested": "delete",
  "reason": "The documents describe it, …", "disposition": null, "note": "", "risk_flag": "none",
  "allowed": ["delete", "human_approves", "keep_human"],
  "not_allowed": [{"disposition": "automate_rules", "reason": "Complex work can't be automated or AI-assisted."}]}]
```
`disposition` is Eric's choice (or `null`); `allowed` lists what he may choose for this step (the rules below); `not_allowed` (R10b, 2026-10-13) gives each other disposition with the reason it is refused, in B.41 order, so the panel explains instead of disabling a choice. Errors `404`.

### PUT /api/elements/{eid}/disposition
`{"disposition": "human_approves" | null, "note": "…", "risk_flag": "none" | "financial" | "safety" | "regulatory"}` (`risk_flag` optional: left out, it keeps its value; `null` disposition clears Eric's choice). Rules (`422` naming the field):
- a step of a **draft** (`409` otherwise), not the start or the end;
- `disposition` one of B.41 ("Choose one of the five dispositions.");
- `automate_rules` and `ai_assisted` are refused for complex or chaotic work ("<Complex> work can't be automated or AI-assisted.") and need a complete AI flag: component, input, output, handoff and basis ("Add a complete AI flag first: component, input, output, handoff and basis.");
- `automate_rules` is refused on a judgment decision or approval ("A judgment step can't be automated by rules.", constraint 7);
- `note` one line, up to 300 characters, no name on the hidden-names list.
Response `200`: the step's row as in `GET …/dispositions`. Audit row "Chose disposition" (before and after: disposition, note, risk flag; and the suggestion at the time). The stored lint report is refreshed.
**Lint L10** (hard failure) now also fails a step whose chosen disposition is `automate_rules` or `ai_assisted` without a complete AI flag, or on complex or chaotic work.

## Value calculator (PRD §3.14, criterion 90, constraint 24) — phase P10b (2026-10-08, R9b)

Indicative hours and cost per step and phase, and what each disposition could release. Deterministic, no AI. Every figure carries its evidence label (B.42: `measured` · `estimated` · `mixed` · `assumed`); scenarios are labelled "Potential, not committed"; money is per step, phase and disposition, never per person. The currency is the `CURRENCY` setting (default `SGD`; the Settings Regional card comes with R10).

### GET · PUT /api/engagements/{id}/role-costs
GET `200`: `{"currency": "SGD", "rows": [{"role_id", "role_name", "hourly_cost": 48.0 | null, "note"}]}`, one row per role of the engagement (not the system roles), in lane order. PUT `{"rows": [{"role_id", "hourly_cost": 48.0 | null, "note": ""}]}`: each row replaces that role's cost (`null` removes it); roles left out keep theirs. Rules (`422` naming the field): a role of this engagement ("Choose one of this engagement's roles."); a loaded hourly cost of 0 to 100,000 ("Give an hourly cost from 0 to 100,000."); `note` one line, up to 200 characters, no name on the hidden-names list. Response `200`: as GET. Audit row "Set role costs" (role names and costs). Errors `404`. Used by: Registers, "Disposition and value" (Role costs form, R10c).

### GET · PUT /api/engagements/{id}/value-assumptions
GET `200`: the five dispositions in B.41 order: `[{"disposition": "automate_rules", "reduction_pct": 80.0, "note": "", "default": true}]` (defaults: Delete 100 · Automate (rules) 80 · AI-assisted 50 · Human approves 30 · Keep human 0). PUT `{"rows": [{"disposition", "reduction_pct", "note"}]}`: each row replaces that disposition's assumption; `reduction_pct` 0 to 100 ("Give a reduction from 0 to 100 percent."). Response `200`: as GET. Audit row "Set value assumptions". Errors `404`, `422`. Used by: Registers, "Disposition and value" (Assumptions form, R10c).

### PUT /api/elements/{eid}/value-override
`{"time_min": 12.0 | null, "volume_month": 400.0 | null, "note": "From the shift roster"}`: Eric's own time per case and volume per month for a step (provenance `R`, used only where nothing is measured or stated, §3.14's order). A step of a draft (`409` otherwise), not the start or end; `time_min` above 0 and at most 10,000 minutes, `volume_month` above 0 and at most 1,000,000; a note is required while either is set ("Say where the figure comes from."), one line up to 300 characters, no hidden name. `null` for both clears them. Response `200`: the step's value row as in `GET …/value`. Audit row "Set value override". Kept on refresh and reopen like the disposition.

### GET /api/versions/{vid}/value?view=done|documented
Default `done`. `200`:
```json
{"currency": "SGD", "view": "done", "potential": "Potential, not committed",
 "steps": [{"element_id", "label", "phase_id", "phase_name", "role_name",
            "time": {"value": 23.9, "label": "measured", "source": "DCS extract: median work 19.9 min, 1.2 times per case"} | null,
            "volume": {"value": 108.3, "label": "measured", "source": "DCS extract: 25 cases a week"} | null,
            "hours_per_month": 43.1 | null, "cost_per_month": 2068.8 | null, "evidence": "measured" | null,
            "missing": ["No hourly cost for Load controller."],
            "disposition": "ai_assisted", "chosen": false, "reduction_pct": 50.0,
            "hours_released": 21.6 | null, "cost_released": 1034.4 | null}],
 "phases": [{"phase_id", "name", "hours_per_month", "cost_per_month", "evidence", "steps_counted", "steps_missing", "steps_without_cost"}],
 "totals": {"hours_per_month", "cost_per_month", "evidence", "steps_counted", "steps_missing", "steps_without_cost"},
 "scenarios": [{"disposition", "reduction_pct", "steps", "hours_per_month", "hours_released", "cost_released"}]}
```
- **Time per case** (minutes of work): measured = the step's main activity's median work × how many of its activities a case has (events ÷ cases; rework counts), from the busiest log matched to it; else the SME's estimate = the step's stated work minutes (from its verified evidence) → `estimated`; else Eric's override → `assumed`.
- **Volume per month**: measured = the step's cases per month from the system records; else Eric's override → `assumed` (no source states volumes).
- **Hours per month** = time × volume ÷ 60 (one decimal); **cost per month** = hours × the lane role's hourly cost (none when the role has no cost: `missing` says so). The step's `evidence` is the inputs' label when they agree, else `mixed`; a phase's and the total's likewise over the steps counted. A step without both inputs has no figure and says what is missing; a phase's and the total's cost sum only the steps with a role cost, and `steps_without_cost` says how many counted steps have hours but no cost (so a partial cost is never shown as the whole).
- **Scenarios**: each step's disposition (Eric's choice, else the suggestion; `chosen` says which) × that disposition's reduction gives the hours and cost it could release; per disposition, summed. Always labelled potential.
- Steps of the view only (start, end and rejected steps left out). Errors `404`, `422` (`view`).
- Used by: the step panel's "Disposition and value" section (R10b) and the Registers' "Disposition and value" list (R10c; As done / As documented switch), only while `value_enabled`.

## Intent (PRD §3.16, §4 Intent and Reality, constraint 25, G16) — phase P13a (2026-10-13)

What the organisation intends: quoted from a `policy_or_charter` source (proposed by S1 intent, P13a-2) or stated by an owner and typed in by Eric. Intent is evidence: it is never drawn from interviews, never inferred from what the process does, and never invented. Nothing proposed counts until Eric confirms it. The Reality views module switch (`reality_views_enabled`, `REALITY_VIEWS_ENABLED`, off by default, decision A) hides the screens; these endpoints work whatever it says, like the other modules' endpoints.

Sources of kind `policy_or_charter` (B.1; guessed from a file name containing "charter" or "policy") are read like any document but are **never drafted from**: the draft and refresh leave them out (they state intent, not how the process runs), so they don't count for source state, readiness or signal strength.

### Intent statement object
```json
{"id": "…", "engagement_id": "…", "scope": "step", "element_stable_key": "…", "element_label": "Approve load plan",
 "phase_name": null, "kind": "control_objective", "origin": "document",
 "text": "Every load plan is approved before release to Ramp.",
 "metric": null, "comparator": null, "target_value": null, "unit": null,
 "source_id": "…", "source_name": "charter_load_control.docx", "anchor": "§2", "quote": "Every load plan is approved before release to Ramp.",
 "owner_role_id": null, "owner_role_name": "", "stated_on": null,
 "label": "Quoted from charter_load_control.docx §2",
 "verification_status": "verified", "rejection_guardrail": null, "status": "confirmed", "note": "", "created_at": "…"}
```
- `scope` `process` · `phase` (with `phase_name`) · `step` (with `element_stable_key`; `element_label` from the current map, `""` when the step isn't on it any more). `kind` B.44; `origin` B.45; `metric` B.49 or `null`, then `comparator` `at_most` · `at_least` · `equals`, `target_value` (a number) and `unit` `min` · `pct` · `count` (all four set or all `null`).
- `label`: "Quoted from <file> <anchor>" for a document, "Target set by <role>, <d Mon yyyy>" for an owner-stated statement (never presented as a quote).
- `text`, `quote`, `label` and `source_name` are shown with names hidden (G10). `verification_status` B.18 (owner-stated: `verified`); `rejection_guardrail` B.20 for a proposal the checks turned down (it can't be confirmed). `status` `proposed` · `confirmed` · `dismissed` (owner-stated statements start `confirmed`: Eric typed them).

### GET /api/engagements/{id}/intent
`200`: the engagement's statements, oldest first, every status. Errors `404`.

### POST /api/engagements/{id}/intent (owner-stated)
`{"scope": "step", "element_stable_key": "…", "phase_name": null, "kind": "policy_rule", "text": "Weight deviations outside tolerance are decided by the Load control lead.", "metric": null, "comparator": null, "target_value": null, "unit": null, "owner_role_id": "…", "stated_on": "2026-10-01"}`. Rules (`422` naming the field): `kind` B.44 ("Choose promise, target, control objective or policy rule."); `scope` ("Choose process, phase or step."); a step scope needs a step of the current map ("Choose a step of the current map."), a phase scope a phase of it ("Choose a phase of the current map."); `text` 1 to 200 characters on one line ("Describe the intent in one line of up to 200 characters.") with no name on the hidden-names list ("Use role names, not people's names."); `metric` B.49; with a metric, `comparator`, `target_value` (0 or more) and `unit` are all required and the unit fits the metric (`*_min` → `min`, `*_pct` → `pct`) ("Give the comparison, the target value and its unit."); without one, all three are left out ("A target value needs a metric."); `owner_role_id` a role of this engagement ("Choose the owner's role."); `stated_on` a date `YYYY-MM-DD`, not in the future ("Give the date the target was set, for example 2026-10-01."). Response `201`: the statement (`origin: "owner_stated"`, `status: "confirmed"`, `verification_status: "verified"`). Audit row "Added intent statement".

### PATCH /api/intent/{iid}
`{"status": "confirmed" | "dismissed" | "proposed", "note": "…", "edits": {"text"?, "scope"?, "element_stable_key"?, "phase_name"?, "kind"?, "metric"?, "comparator"?, "target_value"?, "unit"?, "owner_role_id"?, "stated_on"?}}` (each part optional). Edits follow the POST rules; for a document statement a target value must appear in its quote ("The target value must be in the quoted text.", G5) and the owner and date can't be set. A statement turned down by the checks can't be confirmed (`409` "This statement failed the checks, so it can't be used. Add it yourself as an owner-stated target if it holds."). `note` one line, up to 300 characters. Response `200`: the statement. Audit row "Confirmed intent statement" · "Dismissed intent statement" · "Edited intent statement" (before and after). Errors `404` ("That intent statement doesn't exist."), `409`, `422`.

### DELETE /api/intent/{iid}
`204` for an owner-stated statement. A statement quoted from a document is dismissed instead, so it stays on record (`409` "Dismiss a statement quoted from a document instead; it stays on record."). Audit row "Deleted intent statement". Errors `404`.

### POST /api/engagements/{id}/intent/extract (AI, job; PRD §3.16, G16) — P13a-2
Claude's pass (`S1_extract_intent`) over each ready `policy_or_charter` source, and over the purpose clauses of ready SOPs and manuals (passages containing "to ensure", "so that" or "in order to"); one call per source. Claude sees only those passages (names hidden), the current map's steps (stable key, label) and phase names; never an interview. Each proposal carries `kind`, `text`, a `scope` (with `element_stable_key` or `phase_name`), optionally `metric`, `comparator`, `target_value` and `unit`, the cited passage refs and a verbatim `quote`.
- Checks (G16), in order: G3 the cited passages were sent with that source; G4 the quote is found in them; G5 every number in the text, and the target value, is found in the quote, and every role named is found in the passages; a target is all four fields or none, its unit fits the metric, the text is one line of up to 200 characters. A proposal failing a check is **rejected** with that guardrail. A scope naming a step or phase not on the current map covers the process instead.
- Then `IX_verify` (when the verifier is on in Settings): `not_supported` → rejected `IXV`.
- Stored as document statements: kept ones `status: "proposed"`, `verification_status: "verified"`; rejected ones `verification_status: "rejected"` with `rejection_guardrail`, listed so Eric sees what was turned down (they can't be confirmed). A rerun replaces earlier document statements that are still proposed; confirmed and dismissed ones are never touched, and a proposal repeating one of them (same source and text) is not added again.
- Response `202`: `{"job_id", "engagement_id"}`; the job (`intent_extract`) ends with a message such as "Claude proposed 6 intent statements: 4 passed the checks; 2 were turned down and are listed as rejected.". AI usage is shown on the job.
- Errors: `404`; `409` "Add a policy or charter and wait for it to be read first." when no ready source has anything to read.

### POST /api/versions/{vid}/intent/compare (AI, job; PRD §3.16 design gaps, G16) — P13a-2
Claude's pass (`IX_compare`) pairing **confirmed** intent statements with the documented process: the statements (text, and quote or owner label) and the passages of the engagement's ready SOPs and manuals, names hidden. Each proposal names one statement, the documented passages, a quote from each side and the conflict in at most 25 words.
- Checks (G16): `IX1` both quotes are given and the conflict is 1 to 25 words; G3 the statement was sent and is confirmed, and the documented passages were sent; G4 the intent quote is found in the statement's quote (its text for an owner-stated statement) and the documented quote in the cited passages; G5 every number and role in the conflict is found on one of the two sides. Then `IX_verify` (verifier switch): `not_supported` → rejected `IXV`.
- Stored on the version as proposals (rejected ones too, with the guardrail); a rerun replaces this version's proposals that are still proposed; confirmed and dismissed ones are kept, and a proposal for the same statement and passages is not added again. A proposal counts (D13) only after Eric confirms it.
- Response `202`: `{"job_id", "version_id"}`; the job (`intent_compare`) ends with a message such as "Claude proposed 1 design gap: it passed the checks." or "… 1 was turned down and is listed as rejected.".
- Errors: `404` ("That version doesn't exist."); `409` "This version is published and can't be changed. Reopen it as a new draft." · "Confirm at least one intent statement first." · "Add an SOP or manual and wait for it to be read first.".

### GET /api/versions/{vid}/intent/conflicts — P13a-2
`200`: the version's design-gap proposals, oldest first, every status:
```json
{"id": "…", "version_id": "…", "intent_id": "…", "intent_text": "Screening is proportionate to the client's risk tier.",
 "intent_label": "Quoted from policy_screening.docx §2", "intent_quote": "Screening is proportionate to the client's risk tier.",
 "segment_ids": ["…"], "source_name": "sop_KYC-01.docx", "anchor": "§3.1", "quote": "Every case is screened in full.",
 "conflict_text": "The policy screens by risk tier; the SOP screens every case in full.",
 "verifier_verdict": "supported", "verification_status": "verified", "rejection_guardrail": null,
 "status": "proposed", "note": "", "created_at": "…"}
```
`source_name` and `anchor` are the first documented passage's. Text fields are shown with names hidden (G10). Errors `404`.

### PATCH /api/intent-conflicts/{cid} — P13a-2
`{"status"?: "confirmed" | "dismissed" | "proposed", "note"?: "…"}`. A proposal the checks turned down can't be confirmed (`409` "This design gap failed the checks, so it can't be used."). `note` one line, up to 300 characters ("A note is one line of up to 300 characters."). Response `200`: the conflict. Audit row "Confirmed design gap" · "Dismissed design gap" · "Reopened design gap" · "Noted design gap". Errors `404` ("That design gap doesn't exist."), `409`, `422`.

## Discrepancies (PRD §3.17, §4 Intent and Reality, constraint 26) — phase P13a

Every difference between intent, documents, belief and practice on a version, worked out by fixed rules from facts the app holds (`REALITY_RULES_VERSION`, G15); no AI call is made. Like the intent endpoints, these work whatever the Reality views switch says.

### GET /api/versions/{vid}/discrepancies?view=done
`200`:
```json
{"rules_version": "1", "view": "done",
 "items": [
  {"item_id": "…", "code": "X1", "status": "seen", "types": ["D1", "D11"],
   "location": {"kind": "step", "keys": ["approve-load-plan"]}, "title": "Approve load plan",
   "delta": {"value": 100.0, "unit": "pct", "kind": "measured", "label": "never recorded; 100% of cases"},
   "deltas": [{"type": "D1", "value": 100.0, "unit": "pct", "kind": "measured", "label": "never recorded; 100% of cases"},
              {"type": "D11", "value": 100.0, "unit": "pct", "kind": "measured", "label": "Approve load plan: 100% of cases without a record"}],
   "incidence": 1.0, "cases": 200, "hours_per_month": 0.0, "shown": true,
   "impact_class": "control_exposure", "impact_note": "potential control exposure, for the control owner to confirm",
   "verdict": {"suggested": "correct", "reason": "The control objective is not met: restore the control or remove the cause.",
               "decided": null, "note": "", "decision_owner_role_id": null},
   "evidence": {"documents": 1, "interviews": 0, "system_cases": 200},
   "element_ids": ["…"], "intent_ids": ["…"]}],
 "intents": [{"intent_id": "…", "result": "not_met", "actual": null, "label": "measured", "met_share": 0.0, "cases": 200,
              "documented": null, "documented_meets": null}]}
```
- `view`: `done` only (the As done view; a `documented` value is refused with `422` "Discrepancies are worked out on the As done view.").
- `items`: one per location, in code order, then the process-level types (D9 parallel routes, D10 belief gap) with `code: null`, `impact_class: null` and no verdict. `location.kind`: `step` · `run` (a contiguous run of added steps) · `activity` (a hidden-work log activity; `keys` holds its name) · `order` (D3, two steps) · `design` (D13, always its own code) · `process`.
- `code`: `X1`, `X2` … given the first time a location is seen in the engagement, in order of impact class, then hours a month, then process order; kept for that location in every later version and never reused. A location coded earlier but not found now is listed with `status: "not_seen"` (no figures). Locations not drawn (below 5% of cases and not a control exposure) get no code and are left out.
- `delta`: the first type's figure; `deltas` every type's. `kind` is the figure label (B.50). `hours_per_month`: hours the discrepancy accounts for, from measured figures only (0 when none).
- `impact_class` B.46; `impact_note` "potential control exposure, for the control owner to confirm" on control exposures. `verdict.suggested` B.47 with its reason; `verdict.decided` Eric's verdict, which always wins.
- `intents`: each confirmed statement's evaluation (§3.16): `met` · `not_met` · `unknown`.
- Errors: `404` ("That version doesn't exist.").

### PUT /api/discrepancy-items/{item_id}/verdict
`{"verdict": "codify" | "correct" | "rewrite" | "ask" | null, "note": "…", "decision_owner_role_id": "…" | null}`. `null` clears Eric's verdict (the suggestion shows again). Rules (`422` naming the field): `verdict` ("Choose codify, correct, rewrite or ask."); `note` one line, up to 300 characters ("A note is one line of up to 300 characters."); `decision_owner_role_id` a role of this engagement ("Choose the decision owner's role."). Response `200`: `{"item_id", "code", "verdict_decided", "verdict_note", "decision_owner_role_id"}`. Audit row "Decided discrepancy verdict" (before and after). Errors `404` ("That discrepancy doesn't exist."), `422`. The path uses the item's ID (`item_id` in the GET) because codes repeat across engagements.

## Reality snapshot (PRD §3.18, §4 Intent and Reality, §5.12, constraint 26, G17) — phase P13b (2026-10-14); RV4–RV7 phase P13c (2026-10-15)

Everything the Reality screen draws for one version, worked out by fixed rules (`services/reality`, `reality_copy`, `reality_layout`) from the discrepancy engine's facts, Eric's confirmed intent, his verdicts and the system records. No AI call is made and no AI-written text appears. One snapshot per version (the As done view): a **draft** is worked out when asked and kept while its inputs are unchanged (`inputs_hash`); **publishing freezes** it (when the Reality views switch is on; otherwise the first request for that published version works it out and freezes it). A frozen snapshot is never worked out again, also under newer rules or after a later verdict. The Reality screen, the panel's Discrepancies section and Leadership read only this snapshot, so a figure has one value everywhere (RQ9). Like the intent endpoints, it answers whatever the Reality views switch says; the switch hides the screen.

### GET /api/versions/{vid}/reality
`200`:
```json
{"version_id": "…", "rules_version": "1", "copy_version": "2", "layout_version": "3", "app_version": "1.0.0",
 "inputs_hash": "<64 hex>", "frozen": false, "draft": true,
 "process_name": "Aircraft load control",
 "data_label": "Draft: figures may change",
 "evidence": {"documents": 2, "interviews": 1, "cases": 200, "text": "2 documents · 1 interview · 200 cases"},
 "figures": {"rv1.documented_share": {"id": "rv1.documented_share", "value": 70.0, "unit": "pct", "text": "70%",
                                      "label": "measured", "percent_type": "variant_share"}},
 "tiles": [{"figure": {"id": "rv1.documented_share", "value": 70.0, "unit": "pct", "text": "70%", "label": "measured",
                       "percent_type": "variant_share"},
            "caption": "of cases take the manual's route"}],
 "columns": [{"id": "<phase id>", "name": "Check and load", "kind": "phase", "step_keys": ["load-and-return-lir"]},
             {"id": "process", "name": "Whole process", "kind": "process", "step_keys": []}],
 "columns_note": "",
 "codes": [{"code": "X1", "item_id": "…", "title": "Approve load plan", "types": ["D1", "D11"],
            "impact_class": "control_exposure", "impact_word": "Control exposure", "glyph": "triangle",
            "impact_note": "potential control exposure, for the control owner to confirm",
            "location": {"kind": "step", "keys": ["approve-load-plan"]}, "element_ids": ["…"], "column_id": "<phase id>",
            "delta": {"id": "X1.delta", "value": 100.0, "unit": "pct", "text": "never recorded; 100% of cases",
                      "label": "measured", "percent_type": "incidence"},
            "minutes": null,
            "hours": {"id": "X1.hours", "value": 0.0, "unit": "h", "text": "No time cost measured", "label": "measured", "percent_type": null},
            "verdict": {"suggested": "correct", "decided": null, "shown": "correct", "status": "suggested",
                        "reason": "The control objective is not met: restore the control or remove the cause.", "note": ""},
            "evidence": {"documents": 1, "interviews": 0, "system_cases": 200,
                         "chips": {"documents": true, "interviews": false, "system": true},
                         "sentence": "Evidence: 1 document, no interview, 200 system cases."},
            "control": true, "shown": true, "rank": 1}],
 "intents": [{"id": "…", "kind": "control_objective", "text": "Every load plan is approved before release to Ramp.",
              "scope": "step", "step_keys": ["approve-load-plan"], "result": "not_met", "target": ""}],
 "views": {"rv1": {"id": "rv1", "title": "How different is real Aircraft load control from the manual?",
                   "headline": "Only 70% of cases take the manual's route. 100% of cases leave no record of Approve load plan.",
                   "callouts": [{"code": "X1", "impact_class": "control_exposure",
                                 "lines": ["X1 Approve load plan: never recorded; 100% of cases.",
                                           "Potential control exposure, for the control owner to confirm."]}],
                   "availability": {"state": "ready", "message": "", "action": null},
                   "table": {"columns": ["Route", "Share", "Label", "Codes"], "rows": [["As documented", "70%", "measured", ""]]},
                   "glance": {"basis": "cases", "routes": [{"id": "documented", "name": "As documented", "documented": true,
                              "share": {"…": "a figure"}, "codes": [], "impact_class": null, "other_count": 0}]},
                   "geometry": {"width": 1600, "height": 560, "trunk": {"x1": 80, "x2": 640, "y": 280, "width": 26},
                                "ribbons": [{"route_id": "documented", "path": "M640 280 C…", "width": 18.2,
                                             "style": "solid", "label_x": 1220, "label_y": 280}],
                                "scale_note": "Line width = share of cases (26 px = 100%)"}},
           "rv2": {"…": "as rv1, with", "stack": {"bands": [{"id": "promise", "name": "What we promise",
                     "evidence": "4 confirmed statements", "state": "ready", "message": "",
                     "cells": [{"column_id": "…", "items": [{"kind": "intent", "key": "…", "label": "…", "figure": null,
                                "code": null, "impact_class": null, "result": "not_met", "note": "…"}]}]}],
                   "lens": {"column_id": "…", "label": "Largest loss: Check and load"},
                   "highlighted": ["X2", "X1"], "listed": ["X3"]},
                   "geometry": {"width": 1600, "height": 1000, "columns": [{"id", "x", "width"}],
                                "bands": [{"id", "y", "height"}], "marks": [{"kind", "band_id", "column_id", "x", "y",
                                "width", "height", "lines": ["…"], "code": null, "key": null, "impact_class": null,
                                "style": "solid"}], "lens": {"x", "y", "width", "height", "label_x", "label_y"},
                                "column_labels": [{"id", "x", "y", "lines": ["Check and load"]}],
                                "band_labels": [{"id": "promise", "x", "y", "lines": ["What we promise", "4 confirmed statements"]}]}},
           "rv3": {"…": "as rv1, with", "fix": {"quadrants": [{"id": "as_designed", "name": "Working as designed",
                     "meaning": "Follows the manual and delivers the promise."}],
                     "circles": [{"code": "X1", "zone": "correct"}], "ask": ["X5"],
                     "decide_first": ["X1", "X2"], "limit": 6,
                     "note": "Verdicts are recommendations; the process owner decides."},
                   "geometry": {"width": 1600, "height": 760, "zones": [{"id", "x", "y", "width", "height", "label_x", "label_y"}],
                                "circles": [{"code", "cx", "cy", "r"}],
                                "labels": [{"id": "zone:correct", "x", "y", "lines": ["Correct the practice", "Departs from the manual and falls short of the promise."]}],
                                "scale_note": "Circle area = hours a month"}},
           "rv4": {"…": "as rv1, with", "redline": {
                     "pages": [{"id": "all", "name": "Every documented step", "step_keys": ["draft-load-plan", "approve-load-plan"]}],
                     "steps": [{"key": "approve-load-plan", "label": "Approve load plan", "minutes": null, "ghost": true, "codes": ["X1"]}],
                     "markups": [{"code": "X1", "type": "D1", "kind": "skipped", "keys": ["approve-load-plan"],
                                  "label": "Skipped: Approve load plan", "share": {"…": "a figure"},
                                  "impact_class": "control_exposure", "drawn": true, "tool": ""}],
                     "pills": [{"…": "a figure, id rv4.pill.<step key>"}], "listed": ["X7", "X8"]},
                   "geometry": {"width": 1600, "height": 542, "shapes": [{"kind": "rect", "role": "step-ghost", "x": 129, "y": 172,
                                "width": 130, "height": 72, "x2": 0, "y2": 0, "r": 0, "path": "", "lines": [], "code": null,
                                "key": "approve-load-plan", "impact_class": null, "style": "dashed"}],
                                "scale_note": "The documented steps once, in the manual's order; markups show practice"}},
           "rv5": {"…": "as rv1, with", "time": {
                     "columns": [{"column_id": "…", "name": "Check and load", "manual": {"…": "figure"}, "work": {"…": "figure"},
                                  "wait": {"…": "figure"}, "designed": {"…": "figure"}, "extra": {"…": "figure"}, "complete": true}],
                     "manual_total": {"…": "figure"}, "practice_total": {"…": "figure"}, "multiplier": null, "complete": false,
                     "causes": [{"code": "X6", "title": "Resolve or offload", "minutes": {"…": "figure"}}]},
                   "geometry": {"…": "shapes as rv4", "scale_note": "Both strips share one scale: width is minutes a case"}},
           "rv6": {"…": "as rv1, with", "belief": {
                     "rows": [{"key": "load", "label": "Load", "believed": {"…": "figure (stated)"}, "measured": {"…": "figure (measured)"},
                               "gap": {"…": "figure: 10.0× longer"}, "direction": "longer",
                               "prevalence": "stated in 2 of 3 interviews", "code": null, "impact_class": null}],
                     "note": "A visibility gap, not a competence gap.", "method": "How belief is measured: …"},
                   "geometry": {"…": "shapes as rv4", "scale_note": "Each row has its own scale, from 0 to a little past the larger value"}},
           "rv7": {"…": "as rv1, with", "case": {
                     "route_name": "Repeats Draft load plan", "cases": 36,
                     "label": "A typical case: median timings of 36 cases, not one real case.",
                     "lanes": [{"id": "system", "name": "DCS", "kind": "system"}, {"id": "tool:sheet", "name": "Sheet", "kind": "tool"}],
                     "events": [{"key": "draft-load-plan", "label": "Draft load plan", "lane_id": "system",
                                 "minutes": {"…": "figure, id rv7.event.<n>"}, "recorded": true}],
                     "designed_finish": null, "promise": null, "actual_finish": {"…": "figure"},
                     "tiles": [{"figure": {"…": "figure"}, "caption": "touched outside the system"}]},
                   "geometry": {"…": "shapes as rv4", "scale_note": "Across: minutes since the case started (median timings, not one real case)"}}},
 "legend": {"impacts": [{"impact_class": "control_exposure", "word": "Control exposure", "glyph": "triangle"}],
            "lines": [{"style": "solid", "meaning": "In the system of record, or as documented"}],
            "scales": ["Line width = share of cases"], "data_label": "Draft: figures may change",
            "evidence_key": "D I S: documents, interviews, system records. A filled box: that source shows the gap."}}
```
- **Versions and determinism (G15, G17):** `rules_version` (the discrepancy rules), `copy_version` (the headline and callout templates), `layout_version` (the geometry rules) and `app_version` are stamped on every snapshot. The same inputs give a byte-identical snapshot. `inputs_hash` is the SHA-256 of everything the snapshot is worked out from.
- **`frozen`** is true from publishing on; `draft` is true for a draft. `data_label`: "Draft: figures may change" on a draft; "Version v1.0, validated by [owner name] on [date]" on a published or superseded version.
- **`evidence`**: SOPs and manuals, interview transcripts and system-log cases behind the snapshot (`cases` is `null` without a log); `text` says it in words, for every view's data label.
- **`figures`**: every figure on the snapshot by its ID, each with its unit (`pct` · `min` · `h` · `x` · `count` · ``), the text shown, its label (B.50 `measured` · `stated` · `documented` · `target` · `mixed`; hours beyond the designed time use the value calculator's `measured` · `estimated` · `mixed`) and, for a percentage, its type (`variant_share` adds to 100% · `incidence` overlaps and is never added · `prevalence` "n of N interviews"). Every figure drawn anywhere (tiles, codes, cells, tables) is one of these and carries the same ID and text.
- **`tiles`** (§3.18.5): at most five, in this order, from those that can be worked out (a tile whose inputs are missing is left out, never estimated): share of cases on the documented route (measured), else "n of N steps practised as documented" (stated); cycle-time multiplier, done against the manual's times; the largest control-exposure incidence (D5, D11); the share of cases meeting the first confirmed target with a measured share (D14); hours a month lost to the gaps, all phases: the same figure as the Reality stack's whole-process "Hours a month" (`rv2.hours.process`, measured; shown only with a log and when above 0; rules version 2, 2026-10-20, replacing "hours a month beyond the designed time", which totalled differently and read as a second, contradicting figure); the largest belief-gap multiplier (D10). The `legend` carries `evidence_key`, the key to the D I S boxes (empty in snapshots frozen before copy version 4).
- **`columns`** (§3.18.2): the shared axis of the hero views. The As done view's phases (at most 7, in process order; with more, the phases with a control exposure, then those losing most hours, are kept and `columns_note` says "n phases not shown, none with a control exposure"); a version with fewer than 2 phases uses up to 7 usual-route steps (`kind: "step"`). The last column is always the whole process.
- **`codes`**: one entry per X code drawn on this version, in code order — its identity everywhere (RQ4): the same code, impact word, glyph, title and figures on every view, the panel, Leadership and the pack. `minutes`: extra minutes a case (from the measured hours over the process's cases a month, else the stated wait, extra time or added step's time; `null` when nothing states it). `hours`: hours a month from measured figures only (value 0 when none is measured, shown as "No time cost measured" from copy version 4, so a gap with no time cost doesn't read as unimportant). `verdict.shown` is Eric's verdict when he decided one (`status: "confirmed"`), else the suggestion (`status: "suggested"`); `null` for process-level types. `evidence.chips` D · I · S are filled when that kind of evidence exists. `rank` is the Decide-first order: impact class, then hours, then code.
- **`intents`**: each confirmed intent statement as the snapshot evaluated it (`result` `met` · `not_met` · `unknown`; `target` in words, for example "target at most 10 min"), with the step keys it covers (none for a process-wide statement).
- **`views`**: `rv1` Glance, `rv2` Reality stack and `rv3` Fix or keep (P13b); `rv4` Redline, `rv5` Where the time goes, `rv6` Belief vs evidence and `rv7` Typical case (P13c). Each has its fixed `title` (the executive question), a `headline` (at most 20 words) and up to 3 `callouts` (each at most 2 lines), chosen and filled from the versioned template catalogue with computed values only; `availability` (`state`: `ready` · `partial` · `missing`, the §3.18.3 sentence and the one `action` that fixes it: `add_intent` · `upload_documents` · `import_log` · `draft`); `table`, the view as a table with the same figure texts (its accessible equivalent); its model; and `geometry` for a 1600-wide reference frame (the screen scales it; the UI draws it and never computes layout).
- **rv1 `glance.routes`**: with system records, the routes are the log's variants as read through Eric's confirmed matches: every variant that fits the As documented view joins one grey **As documented** ribbon; each other variant of at least 5% of cases is its own ribbon, named by what it does ("Repeats Draft load plan", "Adds Manual weight override"), with the codes found on it; rarer ones join "Other: n rarer routes" (a route carrying a control exposure always has its own ribbon). Shares are variant shares. Without system records (`basis: "steps"`): "n of N steps practised as documented" and one ribbon per coded deviation, as step counts labelled stated. At most 7 ribbons, ordered by share.
- **rv2 `stack.bands`**: `promise` (confirmed intent on its steps or phase; process-wide statements in the whole-process column), `belief` (the median minutes official accounts state for a step, "stated in n of N interviews"), `documented` (the documented steps with their designed minutes), `done` (the As done steps with their minutes, and each code's branch with its badge and two short lines) and `consequence` (per column: extra minutes a case and hours a month, the sums of its codes' figures). A band without its evidence has `state: "missing"` and its §3.18.3 sentence. `lens`: the column losing most hours a month (else most extra minutes). `highlighted`: at most 5 codes drawn as branches (control exposures first, never hidden), `listed` the rest.
- **rv3 `fix`**: the 2 × 2 of Follows the manual / Departs from it × Delivers the promise / Falls short; each code's circle sits in the zone of its shown verdict (`codify` · `correct` · `rewrite`; `ask` codes sit in the Ask strip below; `as_designed` is the documented route). Circle area is hours a month. `decide_first`: codes by `rank` (6 shown, the rest behind "Show all"). Without confirmed intent every code sits in Ask and `availability` explains how to add intent.
- **P13c geometry (`rv4`–`rv7`)**: a list of `shapes`, each placed by the backend: `kind` `rect` (x, y, width, height) · `circle` (centre x, y and r) · `line` (x, y to x2, y2) · `path` (`path`, with its bounding box in x, y, width, height) · `text` (the box's top-left x, y, width and height; line i at y + 12 + 16 i). `role` says what a shape means (for example `step-documented`, `step-ghost`, `markup-added`, `markup-wait`, `arc-loop`, `manual`, `wait`, `work-extra`, `dot-believed`, `dot-measured`, `lane-system`, `event-off-system`, `promise`); `style` is `solid` · `dashed` · `dotted` · `double`; `code`, `key` and `impact_class` tie a shape to its X code, step and impact. RQ7: no text box overlaps another or a path's box.
- **rv4 `redline`** (§5.12.3): the documented steps once, in one row of at most 12 (paged by phase beyond that). One markup per code and practice type (D1 skipped, D2 added, D3 another order, D4 loops back, D5 goes round, D6 off-system, D7 takes longer, D8 waits, D11 no record, D12 another role), each naming its share; at most 6 drawn, control exposures always; the rest `listed` at the side. `pills`: each step's extra minutes a case (the sum of its codes' minutes). A waiting capsule sits on the connector into its step. Without an SOP or manual: `availability` `missing` with `upload_documents`.
- **rv5 `time`**: per column, the manual's minutes, practice's work and waiting (measured where the log measures them, else stated), the designed part (practice work up to the manual's minutes) and the extra work beyond it; waiting is drawn between steps, never inside one, and both strips share one scale. `causes`: the codes adding minutes, largest first. A column without a stated time shows "No time stated"; totals then say "incomplete" and `multiplier` is `null`.
- **rv6 `belief`**: one row per belief gap (the D10 rule: a step whose official accounts state a time and whose time the system measures in at least 5 cases, differing by a factor of 1.5 or more), at most 6, largest gap first. `believed` is the median of the stated times, never one answer; `prevalence` "stated in n of N interviews". Without system records, or without a stated time on a measured step, `availability` says so.
- **rv7 `case`**: a composite, never one case: the most common route that differs from the documented one with at least 5 cases (else the most common such route); each event's time is the median minutes from case start among that route's cases. Lanes: the log's system of record, each tool named on an off-system step after a route step (at most 4), "Off-system work" when none is named (never counted as a tool), and "Outside the organisation" (`kind: "outside"`) when the scope card says the trigger or the end point is outside the organisation: a "Starts outside" event before the first one and an "Ends outside" event at the actual finish sit in it, with no time of their own; at most 6 lanes and 15 events. Off-system events have no time. `tiles`: tools touched, minutes late against the promise (a confirmed cycle-time target) or the designed time, steps without a record. Without a route of at least 5 cases: `availability` `missing` with `import_log`, no event drawn.
- Errors: `404` ("That version doesn't exist.").

### GET /api/versions/{vid}/reality/export?layout=a3|slide — phase P13d (2026-10-16)
The **Reality pack** (PRD §3.18.6, §7.4; criterion 117): one self-contained HTML file built from the version's **frozen** Reality snapshot (the same figures, codes, headlines and geometry as the Reality screen; G17), for printing or saving as PDF from the browser. `layout`: `a3` (default; A3 landscape pages) or `slide` (16:9, 1920 × 1080 pages, at most 2 callouts per view). Response `200` `text/html; charset=utf-8` with `Content-Disposition: attachment; filename="load-control-v1-0-reality-pack-a3.html"` (`…-reality-pack-slide.html`).
- **Structure (§7.4):** a cover (process, version, owner and date from the data label, signal strength, evidence summary); **Facts**: Glance, Reality stack, Redline, Where the time goes, Belief vs evidence, Typical case, one per page, each with its question as title, its computed headline, the drawing (or its §3.18.3 sentence when its data is missing), its callouts, the legend strip and the data label; **Interpretation**: impact classes by column with the hotspot (the column losing most hours a month, else most extra minutes), and potential control exposures for the control owner to confirm; **Recommendation**: Fix or keep with Decide first (verdicts marked suggested or confirmed); **Appendix**: the discrepancy table (code, types, location, delta with its label, impact, verdict, evidence D · I · S), the confirmed intent statements and the rule, copy and layout versions. Verdicts appear only in Recommendation and the Appendix (a structural check, as Q7).
- **Rules:** the shared design tokens and the self-hosted fonts embedded; no external request (`Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; font-src data:`), no script, no images; role names only; no verbatim interview quotes; 0 hits on the redaction list; text at least 11 px in print (a drawing fills the room its page leaves and is printed only when that keeps its 12.5 px text at 11 px or more, that is when it is at most 852 px tall on A3 or 863 px on 16:9 at its 1600 px width; a taller one is printed as its table, with the sentence "This picture is too large to print legibly on one page, so its figures are printed as a table. The Reality screen shows the picture."); every figure printed is the snapshot's (each carries `data-figure="<id>"`, RQ9).
- An audit row "Exported Reality pack". Answers whatever the Reality views switch says (the switch hides the button).
- Errors: `404` ("That version doesn't exist."); `409 CONFLICT` ("Publish a version with a green quality card first.") unless the version is published or superseded with a green quality card; `422 VALIDATION` (`details.field` `layout`: "Choose the A3 or the 16:9 layout.").

## Readiness (PRD §4, §5.3 guided navigation, §5.4 Draft checklist) — phase P1

### GET /api/engagements/{id}/readiness
Response `200`:
```json
{"key_set": true, "transcripts_ready": false, "documents_ready": true,
 "speakers_unmapped": 0, "draft_exists": false, "blockers_count": 0,
 "nav": {"setup": "done", "interview": "done", "sources": "attention", "draft": "not_started", "review": "not_started",
         "published": "not_started", "matrix": "not_started", "gap_analysis": "not_started",
         "registers": "not_started", "leadership": "not_started", "exports": "not_started"},
 "nav_counts": {"sources": 1},
 "next_step": "sources",
 "missing": ["Add an interview transcript"],
 "recommended": [],
 "signal": null,
 "ready_to_draft": false}
```
- `transcripts_ready`: at least one `interview_transcript` source has `text_status: "ready"`.
- `documents_ready`: at least one SOP, manual, executed artefact or other document is ready (a job description alone doesn't describe the steps).
- `speakers_unmapped`: speaker labels in ready transcripts with no role and not marked Interviewer.
- `blockers_count`: failing hard checks on the current draft's quality card (phase P7; `0` without a draft), worked out when asked.
- A draft needs one source that describes the steps: an interview transcript or a process document (Eric, 2026-10-20; interviews alone since P12, 2026-09-29). The other kind is recommended. A job description alone describes roles, not steps, and a charter is never drafted from.
- `missing`: plain-language list of what the draft still needs, in this order: API key · a source still being read ("Wait for the interview transcript to be read (…)", "Wait for the process document to be read (…)") · with no readable source: "Add an interview transcript or a process document such as an SOP or manual" (with " (job descriptions alone don't describe the steps)" when only job descriptions are there), or, when the only sources couldn't be read, what to fix ("The interview transcript couldn't be read (…). Remove it and upload a new copy") · each ready transcript with unmapped speakers ("Map 1 speaker in interview_transcript.txt"). Empty when `ready_to_draft` is true. File names are shown with names hidden.
- `recommended`: what would make the map stronger but doesn't stop the draft, once one kind of source is ready (or being read): "Add an interview transcript" when documents alone are there; "Add a process document such as an SOP or manual" (or the job-description variant) when interviews alone are there; or a file of the other kind that couldn't be read.
- `signal`: the signal strength of a draft made now, from the ready sources (`null` until a transcript or a process document is ready): `{"level": "strong" | "moderate" | "limited", "label": "Strong" | "Moderate" | "Limited", "score": 3 | 2 | 1, "detail": "…"}`. **Strong**: an interview and an SOP or manual. **Moderate**: an interview with only job descriptions, executed artefacts or other documents. **Limited**: interview transcripts only ("Built from interviews only. Every step is 'practiced only': confirm it with a document or another SME before relying on it."), or process documents only (2026-10-20: "Built from documents only. Every step is 'documented only': it shows the process as written, not as it is done. Confirm it with an interview before relying on it."). Each Limited signal adds its own warning to the quality card, never a blocker.
- `nav` status rules: **setup** done when trigger and end point are filled, otherwise not started. **interview** (PRD v1.10 §5.3, nav order Setup · Interview · Sources …; from 2026-09-30) done once an interview transcript has been uploaded (the interview has happened), otherwise not started; never attention. Until tailored guides exist (phase P4c) the Interview screen offers the standard templates. **sources** not started with no files; done when nothing source-related is missing and no file failed; otherwise attention, with `nav_counts.sources` = source items missing + failed files. **draft** done once a map version exists. **review** not started without a draft; done when every element of the latest version is reviewed and there are no blockers; otherwise attention with the number of elements left plus blockers. **published** and **leadership** done once a version is published. **matrix** and **registers** done once a draft exists (their content exists). **gap_analysis** done once a report is finalised. **exports** done once anything was exported (P7).
- `nav_counts` has an entry only for items in `attention`.
- `next_step`: the first item in nav order that isn't done, never `gap_analysis`, and never `interview` once a process document is ready (the interview is then recommended, not required); `null` when everything is done.

Errors: `404`. Used by: engagement navigation (top bar), Home (card click opens `next_step`; first-run checklist), Sources (readiness line), Draft (checklist, from P3).

## Jobs (PRD §4 Pipeline) — phase P2

Long work runs in one background worker inside the app, one job at a time, in the order it was started. Jobs survive a restart: when the app starts, jobs that were queued or running are run again.

### GET /api/jobs/{job_id}
Response `200`:
```json
{"id": "…", "engagement_id": "…", "type": "draft", "target_id": "<version id>",
 "status": "running", "stage": "Extracting steps from each source", "progress": 0.4,
 "message": "", "error": "",
 "usage": {"calls": 3, "input_tokens": 15400, "output_tokens": 2100},
 "claims": {"verified": 12, "rejected": 1},
 "stages": [{"id": "read", "name": "Reading the documents", "status": "done",
             "started_at": "…", "finished_at": "…"},
            {"id": "extract", "name": "Extracting steps from each source", "status": "running",
             "started_at": "…", "finished_at": null}],
 "created_at": "…"}
```
`status`: `queued` · `running` · `done` · `failed` (with a plain `error`). `type`: `read_source` (P2) · `draft` (P3) · `refresh` (P6) · `gap_internal` and `gap_external` (P10; `target_id` the analysis, `usage` its AI calls, `stages` as in Gap analysis) · `interview_guide` (P4c) · `event_log_import` and `event_log_alignment` (P10b) · `intent_extract` (P13a; `target_id` the engagement) and `intent_compare` (P13a; `target_id` the version), each with `usage`. `target_id`: the source ID for `read_source`; for `draft`, the version being built (`null` until the job starts).
- `usage`: tokens used by this job's AI calls so far (`null` for jobs that make none).
- `claims`: claims of the version being built, checked so far (`verified`, `rejected`).
- `stages`: the draft's stages in order (empty for `read_source`). Stage `status`: `waiting` · `running` · `done` · `failed` · `skipped` (Independent verification when the verifier is switched off in Settings) · `later` (a stage built in a later phase; none since P4). Times are UTC ISO 8601; the screen shows the elapsed time.
Errors: `404` ("That job doesn't exist."). Used by: Sources (reading status), Draft (from P3).

## Draft (PRD §3.7 pipeline, §4, §5.4 Draft) — phase P3

Drafting is one background job of type `draft` running every stage of PRD §3.7 (phase P4): **Reading the documents** (S0: scanned PDF pages are read by Claude), **Extracting steps from each source** (S1, per source and chunk), **Checking every quote against your documents** (G3–G5 and name scrubbing G10, on every claim as it arrives), **Comparing sources** (S2 steps and merges, S3 stances and source states), **Independent verification** (S3b; `skipped` when switched off in Settings), **Building the map** (S4 phases, edges, RACI, details, confidence; then the lint rules, stored on the version) and **Writing validation questions** (S5). Every ready source of the engagement is used and recorded with the version.

The draft version (state `draft`) is created when the job starts: `v0.1` for the first draft, the next number (`v0.2` …) when it replaces an earlier draft. If any stage fails, the version and everything stored for it are deleted ("Nothing was saved."); the usage of the calls already made stays in the AI usage list. A successful draft replaces the earlier draft as long as none of its steps has been reviewed (confirmed, edited or added, from P6); a draft with reviewed steps is never replaced here (refreshing arrives with the review workbench).

**Reading long manuals (2026-11-27, Eric's SOP Section 04 test; DECISIONS 114).** A PDF process document (any kind but an interview transcript) is read tidied: a line repeated at the top or bottom of at least 30% of its pages (and of three or more) is a running header or footer and is left out, as is a contents list (from the first of three or more dot-leader lines on a page) and a line holding only a bullet mark; a line that carries on an unfinished sentence is joined to it, across a page break too (the passage keeps the page it starts on), never past a new numbered item or bullet; each passage carries its top-level section ("6. ONE STOP E-ACCEPTANCE", "Appendix A - Flowchart II"; numbered headings in capitals, never going backwards, and none inside the appendices). Diagram pages stay one passage per box. Files read before this keep their passages until read again (upload them again). Such a document is sent to Claude in parts that follow its sections: whole sections packed together up to about 30,000 characters, a longer section cut at a page break; other documents are still sent in parts of 15 pages (or 150 passages). The reading instructions (S1 document, version 2) name a role only when a cited passage names it, citing the passage that does (an "Action by" column, the heading or sentence saying who carries out the steps), and otherwise leave it empty; grouping (S2, version 5) leaves a step's lane empty when none of its claims names who does it, so it sits outside the lanes for Eric to place (lint and the quality card say so).
**A part that fails (DECISIONS 114).** When Claude's answer for one part of a source can't be used (wrong format twice, cut off, or declined), the part is split in half, at a page break near the middle where there is one, and each half sent again, at most twice and never below 8 passages a half; the draft continues if the halves succeed. If it still fails, the job's error says what happened and where: "Claude's answer for 'Extracting steps from each source' didn't match the expected format twice, even after the app split pages 31 to 38 into smaller parts. Nothing was saved. Try again, or use Copy details to report it." ("was cut off before it was complete" or "was declined for this part of the sources" in its place), and without a split the same sentence without the "even after" part. The error's details keep `part`, `passages`, `splits`, the calls made, `stop_reason` for a cut-off or declined answer, and `reason`: the schema check's message (field paths and messages only, never the answer's text). A repair answer that is cut off is reported as cut off, no longer as a format problem.
**Building a large map (2026-11-30, Eric's SOP Section 04 draft; DECISIONS 115).** A map of more than 12 steps is built in parts: one answer for the phases and edges of every step (`<part name="structure"/>`, schema `S4Structure`), then the steps' details in parts of at most 8 (`<part name="details" steps="…"/>`, schema `S4Details`; each sent only its steps, their claims and the claims not yet tied to any step). A map of 12 steps or fewer is still asked for in one answer, and built in parts if that answer can't be used. A detail part that fails is split in half, down to one step; a step whose details still can't be read, or that its part's answer left out, keeps its label, lane, evidence and lines but no RACI, times or other details (the lint rules and quality card then say what is missing). If that is more than half of the steps, the stage stops: "Claude's answers for 'Building the map' couldn't be read for 14 of 25 steps, even in small parts. Nothing was saved. Try again, or use Copy details to report it." The instructions are S4 assemble version 4. A map built in parts is the same map one answer would give (tested). **Every stage's failure says what happened (DECISIONS 115):** "Claude's answer for '<stage>' was too long and was cut off." or "… was declined." instead of "didn't match the expected format twice" when that is what happened; the details keep `reason` and `stop_reason`.

### POST /api/engagements/{id}/draft
**AI.** Starts drafting. Request: none.
Response `202`: `{"job_id": "…"}`.
Errors:
- `404` engagement missing.
- `409 CONFLICT` "The draft can't start yet: <first missing item>." with `details.missing`: the readiness `missing` list (key, a source being read, a transcript or process document, speakers).
- `409 CONFLICT` "A draft map is already being made." (a draft job is queued or running) or "This draft has steps you've already reviewed. Refresh it from the sources on the Review screen instead." (from P6, when a step is confirmed, edited or added).
- `409 CONFLICT` "This process has a published map. Reopen it as a new draft on the Published screen." (from P7, once a version is published and no draft exists: a new draft from scratch would lose the review).
- `409 COST_LIMIT` (2026-10-19) when a draft spending limit is set (Settings → AI spending) and the estimate below is above it: "This draft is estimated at about US$3.40, above your limit of US$2.00. Raise the limit in Settings, or draft from fewer sources." with `details`: `{"estimate_usd": 3.4, "limit_usd": 2.0}`. The same check applies to refreshing a draft. No limit is set by default.

Used by: Draft screen (Create draft map, Retry).
- **A stopped draft is carried on (R2e, DECISIONS 127):** when `GET …/draft` reports `stopped`, this starts a job on that draft (`target_id` its version): the sources already read and the stages already done are not run again, so no new reading calls are made for them. If the sources drafted from or spine mode changed since it stopped, the stopped draft is deleted and the draft starts from the beginning.

### DELETE /api/engagements/{id}/draft/stopped (R2e; DECISIONS 127)
Delete the stopped draft and everything it read; the next draft reads every source again. Response `204`. Audit row "Deleted stopped draft" (`before: {"label", "stopped_stage"}`). Errors: `404` engagement missing, or "There is no stopped draft."; `409` "A draft map is already being made." (a draft or refresh job is queued or running).

### GET /api/engagements/{id}/draft/estimate (2026-10-19, Eric approved deep review item 5)
What drafting this engagement now would probably cost, before it starts. Response `200`:
`{"sources": 6, "characters": 48210, "input_tokens": 48210, "output_tokens": 24105, "cost_usd": 0.67, "basis": "assumed", "drafts_measured": 0, "model": "claude-opus-5-5", "prices_checked_on": "2026-10-19", "limit_usd": null, "over_limit": false}`
- `sources` and `characters`: the sources a draft would read (ready, not a policy or charter) and the characters of their text.
- `basis` `assumed` (no real draft yet: 1.0 input and 0.5 output tokens per character, a rough rule) or `measured` (tokens per character from the last real drafts and refreshes on this computer, up to 5, any engagement; `drafts_measured` says how many). Mock calls never count.
- `cost_usd`: tokens × the model's price per million tokens from `shared/model_prices.json` (dated `prices_checked_on`; Eric can edit it); `null` when the model has no price there. Rounded to cents. `limit_usd` and `over_limit`: the spending limit, if set, and whether the estimate is above it.
- Errors: `404` engagement missing. Used by: Draft screen (under **Create draft map**).

### POST /api/versions/{vid}/refresh (phase P6)
**AI.** Refresh draft from sources: runs every stage again on the engagement's ready sources and folds the result into the same draft, whose number goes up (`v0.1` → `v0.2`). Request: none. Response `202`: `{"job_id": "…"}` (job type `refresh`, target the draft; progress and stages as the draft job, shown on the Draft screen).
- Steps Eric confirmed, edited, added or rejected stay exactly as they are (constraint 8: locked steps are never written by a pipeline run; a rejection stands): same ID, fields, RACI, evidence and review status. A fresh step with the same key as one of them is dropped in its favour; the fresh lines into it point at it, and its own lines stay (a line whose other end was replaced follows the fresh step with the same key).
- Every other step, line, phase, claim (and the rejected-claims register), gap, question and merge proposal is replaced by the fresh run. A question with exactly the same wording as one already answered stays answered.
- The draft being refreshed stays visible on Review while the run builds (its temporary version has state `building` and is never listed). If a stage fails, nothing changes ("Nothing was saved.").
- An audit row "Refreshed draft from sources" records the labels before and after, how many steps were kept, the run records before and after (below) and `changes` (below).
- **What the refresh changed (anti-drift, 2026-09-30):** among the steps Eric hadn't reviewed, compared by step key with the draft before the refresh: `{"kept": 4, "new_steps": ["Check fuel figures"], "no_longer_drafted": ["Brief the crew"], "renamed": [{"before": "Issue load sheet", "after": "Issue final load sheet"}]}` (activities, decisions and approvals only; labels in process order, names hidden). It is in the audit row's `after.changes`, in the job's message, and on `GET /engagements/{id}/draft` as `last_refresh` so the Draft screen shows it.
Errors: `404` ("That version doesn't exist."); `409` "Only the current draft can be refreshed." · "A draft map is already being made." · "The draft can't start yet: …" (readiness). Used by: Draft screen and Review (P6).

**Run record (anti-drift, 2026-09-30).** Every draft and refresh stamps its version with how it was made: `{"model": "claude-…", "effort": "high" | null, "verifier": true, "instructions": {"S1_extract_interview": "1", …, "question_bank": "1.0"}, "app_version": "1.0.0"}` — `effort` as used (`null` when the model has no effort setting), `verifier` whether the independent verifier (S3b) ran, `instructions` the version of every stage prompt and of the question bank (each version pinned to its wording by the instruction lock). A draft made before this record existed has none (`null`). R2a (DECISIONS 123) adds `"reading_model": "claude-sonnet-5-5"` (the model the reading stages used; `null` in records made before), and the refresh check says "The reading model changed: this draft was read with A; a refresh now reads with B." when it differs.

### GET /api/versions/{vid}/refresh-check
What a refresh would do differently from the run that made this version, so drift between runs made at different times is visible before Eric starts one (warn, never block). Request: none; no AI call (the model's own capabilities aren't looked up).
Response `200`:
```json
{"made_with": {"model": "claude-opus-5-5", "effort": "high", "verifier": true,
               "instructions": {"S1_extract_interview": "1"}, "app_version": "1.0.0"},
 "now": {"model": "claude-sonnet-5-5", "effort": "high", "verifier": false,
         "instructions": {"S1_extract_interview": "1"}, "app_version": "1.0.0"},
 "changes": ["The model changed: this draft was made with claude-opus-5-5; a refresh now uses claude-sonnet-5-5.",
             "The independent verifier checked this draft, but it is now switched off in Settings, so fresh suggestions would reach the map without that second check."]}
```
`made_with` is the version's run record (`null` for a version drafted before run records existed, with `changes` then holding one line saying it can't be compared); `now` is what a refresh would use from Settings and the app's instructions today (`effort` as set in Settings); `changes` is `[]` when both match. Effort is compared only when both are known. Errors: `404` ("That version doesn't exist."). Used by: the Refresh draft dialog on Review.

### GET /api/engagements/{id}/draft
The latest draft job and the current draft, so the Draft screen can pick up a running job after a reload.
Response `200`:
```json
{"job": {"…": "job object as GET /api/jobs/{job_id}"},
 "version": {"id": "…", "label": "v0.1", "state": "draft", "created_at": "…"},
 "summary": {"steps": 8, "needs_check": 0, "verified": 21, "rejected": 0,
             "open_questions": 5, "scrubbed": 0, "outside_flow": 0,
             "outside_flow_questions": 0},
 "last_refresh": null,
 "stopped": null}
```
`job` is `null` before the first draft; `version` and `summary` are `null` without a draft. `steps`: activities, decisions and approvals on the draft; `needs_check`: steps the independent verifier found only partly supported; `verified` / `rejected`: claims; `open_questions`: validation questions still open (including every gap Claude raised); `scrubbed`: names replaced by roles in Claude's answers.
- **Keep the reading (R2e, DECISIONS 127):** a draft job that fails after at least one source's claims were stored keeps its version as a **stopped draft** (state `stopped`): never the current draft, never listed under versions, never reviewed (every review endpoint answers `409`) or published. `stopped` then is `{"version_id": "…", "label": "v0.1", "stage": "build", "stage_name": "Building the map", "sources_read": 3, "claims_kept": 21}` (`null` while a job runs, or with no stopped draft). The failed job's `error` drops " Nothing was saved." and ends "The facts already read and checked are kept: Try again carries on from Building the map without reading the documents again." (also after an unexpected error). Each stage stores its results at its end, so the stage that failed stored nothing. A draft that fails before any source's claims were stored, and a refresh, still delete everything (refresh: unchanged). A draft interrupted by a restart is carried on the same way when its run had recorded its plan.
`job` is the newest draft or refresh job. `last_refresh` (2026-09-30): what the refresh changed, as in the refresh audit row's `after.changes`, when `job` is a finished refresh of the current draft; otherwise `null`. Errors: `404`. Used by: Draft screen.
- **What each source gave (2026-11-27, DECISIONS 114):** `summary.sources` lists the sources the draft was made from, in the order drafted: `{"source_id": "…", "filename": "SOP section 4.pdf", "kind": "sop", "found": 120, "verified": 95, "rejected": 20, "outside_flow": 5, "steps": 14, "reasons": [{"reason": "names a role the cited passage doesn't", "count": 12}]}`. `found` counts the claims the reading stage (S1) checked from that source (`found` = `verified` + `rejected` + `outside_flow`); `steps` the draft's steps (not rejected) built from a claim of it; `reasons` the rejected ones grouped in plain words ("cites a passage that wasn't sent", "quote not found in the cited passage", "quote too long", "names a role the cited passage doesn't", "states a number the cited passage doesn't", "failed another check"), most first. Names hidden. A source deleted since is not listed. `[]` for a draft with no source links.

### GET /api/versions/{vid}/graph
The version's map as the graph of PRD §3.6 (also the future `.json` export): `version`, `process` (name, trigger, end point, KPI, `cycle_time: {elapsed_min, work_min, incomplete_steps}` along the usual route — X5, 2026-10-06: no exception exit, loop back or variation step; where the usual route splits, the longest way in minutes, then in steps; the combined map uses the As done view's), `roles`, `phases`, `elements`, `edges` (`from`, `to`, `kind`, `label`, `sequence_basis`, `view_membership`, `information_payload`, `typical`, `provenance`).
- `?view=done|documented` (2026-10-01, B5): only that view's steps and the lines between them (a line is in a view when its membership is `both` or that view's, and both its ends are). Without it, every step and every line. Any other value: `422`.
- Edge `provenance` (2026-10-01): `O`, or `I` for a line the translation added where one view leaves out the other view's steps. Until each view is drawn on its own (V1), the layout, lint, quality card, exports and leadership read the **combined** map: every step, and every line except those `I` lines with a view membership.
Each element: `id, stable_key, kind, label, lane_role_id, phase_id, time: {work_min, wait_min, text}, complexity, kpi, decision: {mechanism, decider_role_id, rule_or_threshold, escalation}, handoff: {in, out}, raci: [{role_id, letter, contested}], provenance, r_reference, source_state, divergence_types, constraints: [{text, provenance, cause_type, is_key}], k_risk, ai_flag: {component, input, output, handoff, basis} | null, evidence: [{segment_id, source_id, source_kind, stance, anchor, verified, note}], confidence, confidence_breakdown: [{label, delta}], needs_check, review_status, account_summary: {official, lived, unclear}, practice_described, variants, view_membership, work_type, constraint_type, work_type_basis, work_type_status, level, parent_element_id`.
- `work_type` (2026-10-01, C2, PRD §3.12.4, B.29): clear · complicated · complex · chaotic · confused · not_classified; `constraint_type` (B.30) follows from it (clear rigid, complicated governing, complex enabling, chaotic absent; null for confused or not classified); `work_type_basis`: the quoted cues `[{"segment_ids": [...], "quote": "..."}]`, each found in the passages it cites; `work_type_status`: proposed · confirmed · not_classified (no cue passed the checks). Steps Eric reviewed keep theirs. A complex or chaotic step is never an automation candidate (S4 drops such a flag; lint L10 fails one). Null on maps drafted before v1.10.
- `view_membership` (2026-10-01, PRD §3.12.11, B.35) on every element and edge: `both` · `done_only` · `documented_only`. Elements: corroborated, contested, trace-contradicted and not-assessed steps (and start and end) → `both`; practiced-only → `done_only`; documented-only and every `R` element → `documented_only`. Edges: the views both ends are in, except that a line both views could draw is `documented_only` where practice goes another way between the same steps (and `done_only` the other way round). `null` on maps drafted before v1.10 and on lines Eric added.
- `sequence_basis` (2026-10-01, PRD §3.12.10, B.34) on every edge, strongest first: `explicit_order` (the lived account states the order, "first … then", or the line is a stated exit, loop, trigger or end point) · `document_order` (one document describes the steps in that order) · `dependency` (what one step hands over is what the next takes in) · `narration_order` (only the order of mentioning; raises a validation question with reason `sequence`).
- The draft adds the lines each view needs where the other view's steps are left out (rules 1 and 7): in As documented a line of the same kind; in As done a `sequence` line when the lived account states the order, otherwise a **"not described" connector**: `kind: "gap"`, `label: "Not described"`, `view_membership: "done_only"`, with a validation question (reason `not_described`) naming the documented steps in between. No step is ever invented. A map drafted from documents alone (2026-10-20) has no step As done: that view is the start, the end and one "not described" connector between them, and the Review screen opens As documented with the line "No interview or system record describes these steps yet, so As done has none. Showing As documented." (As done can still be chosen).
- `information_payload` (2026-10-01, C3, rule 8): what passes across a line, in the SME's terms (for example "loading report"), when what one step passes on is what the next receives; the stitching adds a **candidate line** (`provenance: I`, `sequence_basis: dependency`, in the views both ends are in) between steps in different lanes with no line yet, even when the two sides come from different interviews. Information passed on that no step receives, or received from no step, becomes a validation question (reason `information`). `typical` (a judgment step's typical response) stays `null` for now.
- `variants` (2026-10-01, PRD §3.12.11): where practice and the documents describe the same step differently, both values, `{"done": {"owner"?, "threshold"?, "time"?, "trigger"?}, "documented": {…}}` (only the attributes that differ; each value checked like every S4 field: an owner must be a known role the step's claims name, numbers must appear in its claims); `null` when nothing differs.
- `account_summary` (2026-10-01, PRD §3.12.3): how many of the step's verified interview claims give the official account (how it is meant to work), the lived account (what the SME does or did) or neither; `practice_described`: `true` when a lived claim describes the step, `false` when only the official account does (shown as "Practice not described"), `null` when the interview gives no account of it.
- `level` and `parent_element_id` (2026-10-06, K2; PRD §3.12.10 rule 9, §3.9 rule 10, B.39): a step whose verified interview claims all answer Landscape questions (`L1`–`L7`, by question ID) and that no document describes is `landscape` (team-level); every other step is `practice`. A practice step in the same lane and phase as a landscape **activity** is linked to it through `parent_element_id` (with several such activities, the one whose label shares most words with the step's; none on a tie). Both are `null` on a map with no landscape step (one level). With `?view=`, the layout, lint and graph of a view draw the **finest level**: a landscape activity with practice steps under it is left out, and its lines go to the practice steps where its own flow starts (those with no line in from another of its steps) and come from those where it ends (no line out to another of its steps); a landscape activity with no practice steps is drawn as a normal activity. The panel shows "Part of: …" and the table view groups the practice steps under it.
- Every source the draft was made from appears in each element's `evidence`; a source that says nothing about the element is `silent` with `segment_id: null` (constraint 4).
- Names on the hidden list are replaced by roles in every text. Verbatim quotes and images are never included.
- Start and end are elements of kind `start` and `end` (from the scope card's trigger and end point) with no confidence. Every draft has them, including one from which no step could be drafted (Eric, 2026-10-19): that map is the start and the end with no line between them, since no source describes what happens there; Eric can add steps after the start (`POST …/elements`) and draw the lines himself.
Errors: `404` ("That version doesn't exist."). Used by: Review (P5), exports (P7).

### GET /api/versions/{vid}/layout
Where the UI draws the version's map (PRD §3.9), worked out on the server; the UI draws exactly these whole-pixel positions and never computes layout. The same graph always gives byte-identical JSON.
Response `200`:
```json
{"canvas": {"w": 1112, "h": 668},
 "lanes": [{"role_id": "…", "label": "Load controller", "step_count": 4, "y": 420, "h": 124}],
 "phases": [{"phase_id": "…", "label": "Plan", "time_window": "T-120 to T-90", "x": 120, "w": 372}],
 "nodes": [{"id": "…", "shape": "rounded_rect", "x": 256, "y": 442, "w": 100, "h": 44,
            "label_lines": ["Draft load plan"],
            "label_pos": {"x": 306, "y": 457, "align": "center"},
            "lens_pos": {"x": 306, "y": 492, "align": "center"}}],
 "edges": [{"id": "…", "kind": "reject", "is_back_edge": true,
            "points": [[430, 70], [430, 62], [292, 62], [292, 442]],
            "label": "Rework", "label_pos": {"x": 424, "y": 53, "align": "right"}}],
 "folded": [], "unplaced": []}
```
- **R0 viewer (2026-12-01, DECISIONS 117):** two optional query parameters, both worked out here so the UI still only draws.
  - `fold`: a comma-separated list of phase IDs to draw folded. Each phase becomes one box, an activity-shaped node with ID `phase:<phase_id>`, in the lane where most of its steps sit (the first such lane on a tie), at its first step's place. Lines into or out of the phase join the box; lines inside it aren't drawn. Unknown, repeated or empty phases are ignored. `folded` lists each box: `{"node_id": "phase:…", "phase_id": "…", "label": "Plan", "step_count": 3}`.
  - `aside=1`: steps with no lane (no role, or a role no longer on the map) are left off the canvas and listed in `unplaced` (element IDs, in process order). Each line through one is bridged, keeping the line into it (so a decision's labelled exit stays labelled).
  - Without the parameters, `folded` and `unplaced` are `[]` and everything else is unchanged.
  - Review asks with `aside=1`, and with `fold` when Eric folds a phase or focuses on one ("Focus on one phase" = every other phase folded).
- `nodes[].id` and `edges[].id` are the graph's element and edge IDs; every element is placed, rejected ones too (drawn faded).
- `shape`: `rounded_rect` (activity) · `pill` (approval) · `diamond` (decision; `w`/`h` is the box around the 36 px square turned 45°) · `circle` (start) · `double_circle` (end).
- `label_lines`: the label wrapped to at most two lines of 16 characters (ellipsis beyond); empty for start and end. `label_pos`: inside the node for activities and approvals, beneath the diamond for decisions; `y` is the top of the first line.
- `lens_pos`: where the lens line goes (`y` = its top). `align` is `left` when a line leaves or enters the node's bottom, so the text sits beside it.
- `points`: the corners of an orthogonal line from source to target. `is_back_edge`: drawn dashed along the track 14 px below the top of the upper lane.
- `label_pos` of an edge: the centre line (`y`) and left, centre or right edge (`x`, per `align`) of its label chip; `null` when the edge has no label.
- **Per view** (2026-10-01, PRD §3.12.11, V1): `?view=done|documented` lays out only that view's steps and lines (G2a: As done, G2b: As documented); `&show_other=true` also places the steps only in the other view, with `ghost: true` on them and on the lines only the other view draws (the UI draws them at 20% opacity with a dashed outline and the label "Only in the documented version" or "Only in practice"; no marker is added). Without `view`, the combined map (both views' steps, without the lines added for one view) as before. The response carries `view` (`"done"`, `"documented"` or `null`); every node and edge carries `ghost` (false unless `show_other`). A `gap` edge ("not described" connector, As done only) is drawn dashed with its label. Any other `view` value: `422`.
Errors: `404` ("That version doesn't exist."). Used by: Review (P5).

### GET /api/versions/{vid}/lint
The lint report of PRD §3.7 (L1–L12), stored on the version when the draft is built:
```json
{"failures": [{"rule": "L4", "element_id": "…", "message": "Decision \"Deviation in limits?\" needs at least two labelled exits; it has 1."}],
 "warnings": [{"rule": "L12", "element_id": "…", "message": "Activity \"Issue load sheet\" has no time stated."}]}
```
Each issue also has `view` (2026-10-01, B5): `null` for a check on the map as one; `"done"` or `"documented"` for a view's own flow checks (PRD §3.12.11), with the message starting "As done:" or "As documented:". Per view: every step reachable from the start (L9), every step but the end with a way out (L9), every exit the view draws labelled (L4 decisions, L5 approvals); "not described" connectors are an L12 warning per view. On the map as one, each line whose sequence basis is `narration_order` is an L12 warning ("The line from "A" to "B" rests only on the order the sources mention them."), with its validation question. The same report feeds the quality card and the publish blockers. Failures block publishing (P7); warnings are listed beneath the quality card. Since P5 the warnings include "The map has n line crossings; consider changing the lane order." (L12, more than 3 crossings in the layout). A version without a stored report is linted on request.
2026-10-06 (K3, PRD v1.10 L12): two more warnings on the map as one: "n decisions, approvals or judgment steps without a confirmed work type: "…", "…", "…" and n more." (`element_id` the first of them; none on maps drafted before v1.10) and, when the version was drafted from at least one interview, "Fewer than three kinds of story: none yet about a time it went well (M5.1); a time it went badly (M5.2); a time something surprised (M5.3)." naming only the kinds missing.
Errors: `404`. Used by: Draft summary (P4), Review Lint tab (P6), quality card (P7).

### GET /api/versions/{vid}/quality-card (phase P7)
The publish quality card of PRD §7.2, worked out afresh for a draft (and stored with it); a published version returns the card stored when it was published.
Response `200`:
```json
{"checks": [{"id": "Q1", "name": "Provenance green", "status": "pass", "hard": true,
             "detail": "All 8 steps are tagged O, I or R."},
            {"id": "Q10", "name": "60-minute validatable", "status": "warning", "hard": false,
             "detail": "30 steps and 5 lanes: consider splitting by phase."}],
 "warnings": ["Activity \"Issue load sheet\" has no time stated."],
 "all_green": false}
```
- `status`: `pass` · `fail` (hard checks Q1–Q9) · `warning` (Q10 only, when above 25 steps or 6 lanes). `all_green`: every hard check passes.
- 2026-10-06 (K3, PRD v1.10–1.11 §7.2): **Q11** "Work types confirmed" (warning): every decision, approval and judgment step (mechanism judgment, or complex or chaotic work) has a work type Eric confirmed (`PUT /elements/{eid}/work-type`); detail "n decisions, approvals or judgment steps without a confirmed work type: “…”, “…”, “…” and n more."; passes on maps drafted before v1.10 (no work types). **Q12** "System alignment complete" (warning) is on the card only when the engagement uses system records (P10b): every imported log activity aligned or marked hidden work. Checks are always in order Q1…Q11(, Q12). **R2c (DECISIONS 125), spine mode only:** **Q13** "Stage limits" (hard): detail "2 stages, none with more than 6 lanes." or "At most 6 lanes in a stage: Accept & Secure (7 lanes). Merge lanes, or split the stage." and/or "8 stages: at most 7 in the overview. Merge stages."; fewer than 3 stages adds the warning "Only 2 stages locked: an overview reads best with 3 to 7.". **Q14** "Checked by risk" (`hard: false`, always `pass`): "Independently checked: every decision and approval (3), and 1 of 3 other steps (a fixed 10% sample)." or "The independent verifier is off in Settings: no step was checked twice.". Order: … Q12, Q13, Q14.
- Q1 every step on the map tagged O/I/R and every R with a reference · Q2 every O/I step with at least one verified passage (an `O` step added from hidden work may instead rest on its system trace: a confirmed match recorded in at least 5 cases, R8) and no unverified claim behind any step · Q3 no lint L4/L5 failure · Q4 no L6–L9 or L11 failure · Q5 no L10 failure · Q6 no unreviewed step, pending merge, open image suggestion, or unconfirmed step needing a check · Q7 the rendered Master Process Map and HTML map have exactly the three sections in order, and recommendation content (AI flag blocks, knowledge risks, external practice, questions) only in section 3 · Q8 no name from the redaction list in any rendered export (md, json, csv, html) · Q9 no image data or image reference in any rendered export.
- `warnings`: the lint warnings (steps without time, activities without KPI, AI flags outside 3–7, line crossings, large map), and, for a map drafted from interviews only, "Signal strength: Limited. Built from interviews only; confirm the steps with a document or another SME before relying on them." (a warning, never a blocker). Rejected steps are not on the map and count for nothing. Each failing detail names what to fix; names hidden.
Errors: `404` ("That version doesn't exist."). Used by: Review banner and quality popover (P7), readiness `blockers_count`, publish.

## Views: alignment matrix, registers, cause library (PRD §4 Views, §5.4 Matrix and Registers) — phase P9

### GET /api/versions/{vid}/alignment-matrix
How each kind of source stands on each step (PRD §3.7 Stage 3: classified, never reconciled). One row per step (activity, decision, approval; not start, end or rejected steps), in process order:
`{"element_id", "label", "kind", "sop", "interview", "sme_official", "sme_lived", "jd", "artefact", "state", "divergence_types": [...]}`.
- **SME official · SME lived** (P9u-2, 2026-10-07; PRD §6.3 P9 "four layers", §3.12.3): the interview column split by the account the interview gives of the step. A layer takes the `interview` cell when the step's verified interview claims include that account (official: how it is meant to work; lived: what the SME does or did); it is `silent` when the interview speaks of the step but only with the other account; `account_unclear` when the interview speaks of it only with claims whose account is unclear (neither layer can claim it; never guessed); and the `interview` cell itself when that is `silent` or `not_applicable`.
- Columns: `sop` = SOPs, manuals and other documents · `interview` = interview transcripts · `jd` = job descriptions · `artefact` = executed artefacts.
- Each cell is `supports` · `contradicts` · `silent` · `not_applicable`: `contradicts` if any source of that kind contradicts the step, else `supports` if any supports it, else `silent` if the draft was made from a source of that kind (silence is never contradiction), else `not_applicable` (no source of that kind). A recommended (`R`) step is not assessed: every cell is `not_applicable`. Cells count the same stances as the step's source state.
- `state` and `divergence_types` are the step's own (B.4, B.5). Labels have names hidden. Works for drafts and published versions.
Errors: `404` ("That version doesn't exist.").

### GET /api/versions/{vid}/registers
Everything a register lists for one version (PRD §4 Views, §5.4 Registers), from its own steps (not rejected ones), names hidden:
```json
{"k_risk": [{"element_id", "label", "lane", "k_risk"}],
 "ai_flags": [{"element_id", "label", "lane", "mechanism", "component", "input", "output", "handoff", "basis"}],
 "constraints_by_cause": [{"cause_type": "single_point_knowledge" | … | null,
                           "constraints": [{"element_id", "label", "text", "is_key", "provenance"}]}],
 "external_practice": [{"element_id", "label", "r_reference"}],
 "questions": [question objects as GET /versions/{vid}/questions],
 "rejected_claims": {rejected claims as GET /versions/{vid}/rejected-claims}}
```
Steps in process order. `constraints_by_cause`: one group per cause type that has constraints, in B.9 order, then `null` (no cause type recorded); key constraints first within a group. `lane` is the lane role's name; `mechanism` the step's decision mechanism (so a judgment step's flag reads as support only). Errors: `404` ("That version doesn't exist.").

### Cause library (PRD §3.5 `cause_library`, §3.11)
Engagement-level entries, one per step and divergence type, pending until Eric confirms or refutes them. When a draft is made or refreshed, an entry is added (never twice for the same step key and divergence type; existing entries and their validation are kept) for each step on the map whose source state is `contested` or `trace_contradicted`:
- `pattern`: the divergence notes on the step's contradicting evidence (for example "Threshold divergence: 10 min in SOP vs up to 15 min in practice"), else "The sources disagree about “<step>”." Observed fact, provenance `O`.
- `inferred_cause` and `cause_type`: only from a constraint recorded on the same step with a cause type (key constraints first), provenance `I`; otherwise empty, meaning "not known yet: ask your SME". No AI call and no guess.
An entry as returned: `{"id", "element_stable_key", "element_id", "element_label", "divergence_type", "pattern", "inferred_cause", "cause_type", "provenance", "validation_result": "pending" | "confirmed" | "refuted", "created_at"}` — `element_id` and `element_label` are the step with that key on the current map (`null` and the last known label if it is no longer there); names hidden.

### GET /api/engagements/{id}/cause-library
All entries, in the order they were added. Errors: `404` ("That engagement doesn't exist. It may have been deleted.").

### PATCH /api/cause-library/{cid}
Request `{"validation_result": "pending" | "confirmed" | "refuted"}` → the entry. Audit rows "Confirmed cause" · "Refuted cause" · "Reopened cause". Errors: `404` ("That cause-library entry doesn't exist."); `422` (field `validation_result`: "Choose pending, confirmed or refuted.").

## Leadership view (PRD §4 Views, §5.4 Leadership) — phase P11

Where the process jams and why, for a **published** version: worked out from its map every time it is asked for (no AI call), kept in three separate parts (constraint 9). Only steps count (activities, decisions and approvals), never rejected ones. Every figure carries the IDs of the steps behind it (`element_ids`), so the screen can open them. Roles only; no person is named, scored or rated (constraint 10).

### GET /api/versions/{vid}/leadership
Response `200`:
```json
{"version": {"id", "label", "state"},
 "facts": {"phases": [{"phase_id", "name", "work_min", "wait_min", "rework_loops", "handoffs",
                       "divergence_counts": {"threshold": 1},
                       "links": {"work": [...], "wait": [...], "rework_loops": [...], "handoffs": [...],
                                 "divergence": {"threshold": [...]}}}],
           "sources": 5},
 "interpretation": {"causes": [{"cause_type", "systemic": true, "reason", "phases": [{"phase_id", "name"}],
                                "lanes": ["…"], "evidence_weight": {"supporting": 3, "sources": 5},
                                "confidence": 0.72, "constraints": [{"element_id", "label", "text", "is_key"}],
                                "element_ids": [...]}]},
 "recommendation": {"recoverable_wait_min": 15, "recoverable_wait_element_ids": [...],
                    "rework_loops": 3, "rework_element_ids": [...],
                    "ai_flags": [{"element_id", "label", "lane", "mechanism", "component", "input", "output", "handoff", "basis"}],
                    "decisions_needed": [{"cause_type", "text"}]}}
```
- **Facts, per phase** (in phase order; steps with no phase under "No phase"): `work_min` and `wait_min` add up the steps' times (steps without a time add nothing; `links.work` / `links.wait` list the steps that do); `rework_loops`: lines of kind `rework` or `reject` leaving a step of the phase; `handoffs`: lines of any kind between two steps in different lanes, counted in the phase of the step they leave; `divergence_counts`: steps of the phase by divergence type (B.5). `sources`: the sources the version was drafted from.
- **Interpretation, one entry per cause type** (B.9) found on the steps' constraints, in B.9 order. **Systemic** when the cause constrains 2 or more steps that sit in different lanes or different phases (it is not one team's local issue); otherwise **Local**. `reason` says which in plain words (for example "On 2 steps in 2 lanes: Load controller, Ramp."). `evidence_weight`: how many of the version's sources support at least one of those steps (a verified "supports" passage), of all its sources. `confidence`: the average confidence of those steps (their own confidence, worked out when the map was built), rounded to 2 places; `null` if none has one. Constraint texts have names hidden.
- **Recommendation:** `recoverable_wait_min`: waiting time on steps constrained by a systemic cause (time a fix to that cause could win back); `rework_loops`: all rework and reject lines; `ai_flags`: up to 3 steps with an AI flag, rule-based decisions first (automation candidates), then by confidence, in the fixed five-field block (a judgment step's flag is support only); `decisions_needed`: one line per **systemic** cause, with the text Eric saved (empty until he writes one).
- **Reality figures** (P13b, 2026-10-14; G17): while the Reality views switch is on, `reality` holds the figures Leadership shares with the Reality views, read from the version's frozen Reality snapshot: `{"data_label": "Version v1.0, validated by … on …", "tiles": [{"figure": {figure}, "caption": "of cases follow the manual"}]}` (the same tiles, IDs and texts as the Glance view); `null` while the switch is off.
Errors: `404` ("That version doesn't exist."); `409` "The leadership view shows a published map. Publish this draft first, then open Leadership." (a draft).

### PUT /api/versions/{vid}/leadership/decisions
Request: `[{"cause_type": "system_fragmentation", "text": "Fund one digital loading report across ramp and load control."}]` — the "Decision needed" lines (up to 500 characters each; an empty text clears a line). Replaces the version's saved lines. Response `200`: the `decisions_needed` list as above. An audit row "Saved leadership decisions". Allowed on published and superseded versions (the lines are Eric's notes about the map, not map content).
Errors: `404`; `409` (a draft, as above); `422` (field `cause_type`) "Decisions are recorded for systemic causes only." or (field `text`) "Keep each decision under 500 characters."

## Gap analysis (PRD §3.11, §4 Gap analysis, §5.4) — phase P10

Two advisory analyses Eric starts himself on any draft or published version. They produce a report of findings and **never change the map** (constraint 22); every kept finding waits for Eric's disposition.

A report as returned by `GET /api/gap-analyses/{gid}`:
```json
{"analysis": {"id", "version_id", "version_label", "mode": "internal" | "external",
              "status": "brief_draft" | "queued" | "running" | "draft_report" | "finalised" | "failed",
              "job_id", "error", "created_at", "completed_at", "finalised_at", "notes": [],
              "counts": {"kept", "rejected", "open", "needs_check"}},
 "findings": [finding, …], "rejected": [finding, …], "questions": [finding, …],
 "sources": [{"id", "url", "title", "domain", "page_age", "tier", "returned_in_results"}],
 "brief": {"brief": {…}, "text", "confirmed", "scan": {"hits": [{"text", "reason"}]}} | null,
 "usage": {"calls", "input_tokens", "output_tokens"} | null, "search_count": 0}
```
- `notes` (analysis): plain-language notes about the run, e.g. "The search limit was reached before the research finished, so this report may be incomplete." (a web search tool error, kept as a partial result) or "Left out as not a gap (the map already does this): “…”." `sources` and `brief` are for Analysis B (`[]` and `null` for A).
A finding: `{"id", "section": "fact" | "interpretation" | "recommendation", "finding_type" (B.22 or B.23), "title", "text", "element_ids": [...], "elements": [{"id", "label"}], "evidence": [{"side": "documents" | "practice" | "external" | "system", "source_id", "source_kind", "source_name", "stance", "segment_id" | null, "anchor", "quote", "url", "tier", "page_age", "citation_id"}], "basis", "provenance": "O" | "I" | "R" | "", "severity": "high" | "medium" | "low" | null, "evidence_strength": "strong" | "weak" | "dated", "comparison": "absent" | "different" | null, "verification_status": "verified" | "rejected", "rejection_guardrail", "rejection_reason", "verifier_verdict": "supported" | "partial" | "not_supported" | "not_run", "needs_check", "question", "notes": [], "disposition" (B.25), "disposition_note", "created_item_ref", "gap_class" (B.32) | null, "stated_reason", "cause_type" (B.9) | null}`.
- External evidence (Analysis B): `side` `external`, `source_kind` and `tier` the source tier (B.24), `source_name` the page title, `url`, `page_age`, `citation_id` (c1 …), and `quote` the cited text cut to at most 25 words. `url`, `tier`, `page_age` and `citation_id` are empty for internal evidence; `source_id` (the engagement's source, to open it in the viewer) is empty for external evidence.
- Finding `notes`: plain-language flags, e.g. "A link to a step that isn't on this map was removed." (GX6) or "Confirm with your compliance team; this is not legal advice." (a legal or regulatory finding).
- `findings`: kept findings in report order (facts, then interpretation, then recommendation; high severity first within a section). `rejected`: findings a guardrail or the verifier turned down, with the guardrail (`G3` passage, `G4` quote, `G5` number or role, `GAV` gap verifier); shown in a collapsible section, never as findings. `questions`: causes the sources don't explain (`question` holds the suggested SME question; `provenance` and `severity` empty) — they are dispositioned like findings.
- `needs_check`: the verifier found the finding only partly supported (`partial`).
- Names on the hidden list are replaced by roles in every text; `quote` is the passage words the finding cites (names hidden); a silent side has `segment_id: null` and no quote.
- `usage`: tokens of the analysis's AI calls. `search_count`: web searches used (Analysis B).
- **Reality gaps** (2026-10-01, C4b, PRD §3.12.7, criterion 56, A.8): `finding_type` may also be `known_adaptation`, `unknown_rule`, `disclosure_gap`, `control_gap` or `constraint_mismatch`. Analysis A sends each diverging step's interview accounts (official or lived, with the reason the SME stated, already found in the passage) and its work type with the cue passages. The gate adds: a **known adaptation** must quote the step's official account and its lived account, each from that account's own words (the two may share a passage), and needs no documents side; a **constraint mismatch** needs every step it names to be complex or chaotic work and a quote of what the documents prescribe. Only reality gaps have a `gap_class`: the class Claude proposes is kept only when its `stated_reason` is found word for word in an interview passage the finding cites (then `cause_type` too); otherwise the class is `unexplained`, `stated_reason` and `cause_type` are empty, a note says so if a reason was given but not found, and the report adds the question 'On "<step>": Why do people do it this way?' (the bank's M6.4) for the SMEs. Other findings have `gap_class: null`, `stated_reason: ""`, `cause_type: null`. While open, `gap_class` is the proposal; once decided, Eric's final class. Reality gaps take severity by the §3.11.1 rule, which names none of them (low). The Markdown export shows the class, whether it came from a stated reason and the cause type, never the reason's words (no passage words in documents-vs-practice exports).

### POST /api/versions/{vid}/gap-analyses/internal
**AI.** Analysis A, documents vs practice (PRD §3.11.1). Request: none. Response `202`: `{"analysis_id", "job_id"}`; the job (type `gap_internal`, target the analysis) runs:
1. **Finding where the sources differ** (no AI): every step whose source state is `contested`, `documented_only`, `practiced_only` or `trace_contradicted`, or that has a contested RACI entry, with each source's stance, the passages behind it and the divergence notes (threshold, timing, ownership, trigger).
2. **Explaining the differences** (`GA_internal`): Claude sees only that set and the passages it cites (names hidden) and returns findings of the B.22 types, each with evidence, plus causes it can't explain as questions.
3. **Checking every quote against your documents** (no AI): every evidence item must cite a passage it was given (G3) and quote it (G4); numbers and roles in a finding must be in its passages (G5); every step it names must be in the set (G3); it must have evidence from both sides — the documents and practice — where a side's silence (from the set) counts as that side's evidence; a pattern or likely cause (`interpretation`) needs a basis citing what the SMEs said (interview passages), else it is rejected (G3). Names are replaced by roles (G10).
4. **Independent verification** (`GA_verify`, follows the verifier switch; `skipped` when it is off): sees each finding and its passages only; `not_supported` → rejected `GAV`; `partial` → kept with `needs_check`.
5. **Writing the report** (no AI): severity by the §3.11.1 rules; provenance `O` for facts, `I` for interpretation and recommendation.
6. **System records** (no AI; R6, 2026-10-08; PRD §3.13.6, criterion 88): from every imported log of the engagement, using only the alignment rows Eric has **confirmed**, facts (`section: "fact"`, provenance `O`, `verifier_verdict: "not_run"`) of these B.22 types, each resting on at least 5 cases:
   - `hidden_work`: an activity Eric confirmed as hidden work. `element_ids`: the matched step it most often directly follows, if any. Severity **High** when that step is a decision or approval, else **Medium**.
   - `offline_work`: a step Eric confirmed as having no system record, when an interview describes it (source state other than `documented_only`). **Medium** on a decision or approval, else **Low**.
   - `dead_control_candidate` (stronger evidence): a documented-only approval or decision Eric confirmed as having no system record. When Claude's findings already name the step as a dead-control candidate, the system evidence and a note are added to that finding; otherwise a new finding is made. **High**.
   - `sequence_drift`: a step the system trace contradicts (R5b: the system records it before the step the map puts first). **High** on a decision or approval, else **Low**.
   - `estimate_gap`: a stated time (each account's own words: the SME's and the documents' time texts, or the step's time) that differs from the measured median work of the step's main activity by more than 50%. Needs end times and a single minutes figure in the text. **Medium** on a decision or approval, else **Low**.
   - `measured_rework`: the step's activities occur more than once in over 10% of cases. **Medium**.
   System evidence: `{"side": "system", "source_id": <log ID>, "source_kind": "system_log", "source_name": <log name>, "stance": "supports" | "contradicts" | "silent", "segment_id": null, "anchor": "2026-03-02 to 2026-04-26" (the log's window, or ""), "quote": ""}` — figures, never a quote or a user ID; the figures are in the finding's text.
With no step that differs and no system finding, the report is empty and no AI call is made. If a stage fails, the analysis is `failed` with the job's plain error and no findings. The map is not changed.
Errors: `404` ("That version doesn't exist."); `409` "A gap analysis is already running for this version." (one of its analyses is queued or running).

### POST /api/versions/{vid}/gap-analyses/external
Analysis B, external best practice (PRD §3.11.2): creates the analysis (status `brief_draft`) with a research brief drafted from the version, deterministically (`gap.build_brief`). **No AI call; nothing is sent.** Request: none.
Response `201`: `{"analysis": {…}, "brief": {"brief", "text", "confirmed": false, "scan": {"hits": [...]}}}`.
- `brief`: `{"process_name", "industry", "adjacent_industries": [...], "region", "steps": [...], "questions": [...], "max_searches": 10, "allowed_domains": [], "blocked_domains": [], "recency_years": 5}` — the process name and step labels (activities, decisions and approvals, not rejected ones) made generic: every confidential term (Setup), every name on the hidden list and every figure removed; industry and adjacent industries from Setup; the four default research questions.
- `text`: exactly what would be sent to web search (process, industry, adjacent industries, region focus, steps, questions). The search limit and domain lists go to the search tool's settings, not the text.
- `scan`: the confidentiality scan of `text` (PRD §3.11.2): every name on the hidden list ("A name from your list of names to hide"), every confidential term ("A confidential term from Setup"), every number or time copied from the map ("A number or time copied from the map") and every run of 8+ consecutive words found in a transcript or document passage ("Words copied from your sources").
Errors: `404` ("That version doesn't exist.").

### PATCH /api/gap-analyses/{gid}/brief
Request `{"brief": {…brief as above}, "confirmed": true | false}` (`confirmed`: "This brief contains no confidential information" is ticked). Saves the brief and returns the same shape as the POST above, with a fresh scan. Allowed while the analysis is `brief_draft` or `failed`.
Errors: `404` ("That gap analysis doesn't exist."); `409` "This analysis has already run. Start a new one to change the brief." (or it is Analysis A); `422` with the field: search limit 3–20, recency 1–30 years, "Use allowed domains or blocked domains, not both." (the API rejects requests with both).

### POST /api/gap-analyses/{gid}/run
**AI with web search.** Runs Analysis B from the saved brief. Request: none. Response `202`: `{"analysis_id", "job_id"}`; the job (type `gap_external`) runs:
1. **Searching the web with your brief** (`GB_research`, the web search tool; `max_uses` = the brief's search limit, at most `WEB_SEARCH_MAX_USES_CAP`): only the brief text is sent — never sources, the map, names or confidential terms. Every search result (URL, title, page age) and every citation on the answer (URL, title, cited text) is captured; citations get IDs `c1` … . A tool error (e.g. `max_uses_exceeded`) is kept as a partial result with a plain note on the analysis.
2. **Organising the findings** (`GB_structure`, no tools): the cited answer becomes findings of the B.23 types, each citing only captured citation IDs, with the steps of the map it concerns and whether the practice is `absent`, `different` or `aligned` (the step list with labels, names hidden, is sent here as in drafting — never to web search).
3. **Checking every finding against its sources** (no AI): GX1–GX6 (`grounding.verify_citations`): no citation → rejected `GX1`; a cited URL the search didn't return → `GX2`; claim or quote not in the cited text → `GX3`; vendor or unknown sources only → kept, weak evidence (`GX4`); every source older than the recency limit → kept, dated (`GX5`); a step reference not on the map → link removed with a note (`GX6`).
4. **Independent verification** (`GB_verify`, follows the verifier switch): `not_supported` → rejected `GAV`; `partial` → kept with `needs_check`.
5. **Writing the report** (no AI): findings the map already follows (`aligned`) are left out as "not a gap" (a note on the analysis); severity by `gap.severity_external`; provenance always `R`; the compliance note on legal or regulatory findings; `search_count` stored.
If a stage fails, the analysis is `failed` with the job's plain error and no findings; it can be run again. The map is not changed.
Errors: `404`; `409 BRIEF_NOT_APPROVED` "Tick “This brief contains no confidential information” before running the research." or "Remove the highlighted items from the brief before running the research." (scan hits); `409 WEB_RESEARCH_DISABLED` "Web research is switched off. Turn it on in Settings first."; `409` "A gap analysis is already running for this version."; `409` "This analysis has already run. Start a new one to run the research again." (a `draft_report` or `finalised` analysis, or Analysis A). A web search switched off for Eric's Anthropic organisation fails the job with "Web search isn't enabled for your Anthropic organisation. See the README, 'If something goes wrong'."

### GET /api/versions/{vid}/gap-analyses
Every analysis of the version, newest first: the `analysis` objects above. Errors: `404`.

### GET /api/gap-analyses/{gid}
The report above. Errors: `404` ("That gap analysis doesn't exist.").

### PATCH /api/gap-findings/{fid}
Eric's decision on one kept finding or question (PRD §3.11.3). Nothing changes the map without this. Request:
`{"disposition": "added_question" | "added_cause" | "added_step" | "dismissed", "note": "", "step": {"kind", "label", "lane_role_id", "after_element_id", "mechanism"}, "gap_class": B.32}` (`step` only for `added_step`; `gap_class`, optional, only for a reality gap: the final class Eric keeps, otherwise the proposed class stays; for another finding `422` "Only reality-gap findings have a gap class.").
Response `200`: the finding, with `disposition`, `disposition_note` and `created_item_ref` (`question:<id>`, `cause:<id>` or `element:<id>`).
- **added_question**: a validation question (reason `gap_analysis`, `origin_ref` the finding) in the engagement's **current draft**, on the draft's step with the same key as the finding's first step (if any). The wording: the finding's `question` for a cause the sources don't explain; otherwise "<title>: which account is right in practice?" (documents vs practice) or "Should the process include this practice: <title>?" (external).
- **added_cause** (documents vs practice only): a cause-library entry for the finding's first step and divergence type (`threshold_gap` → threshold, `ownership_mismatch` → ownership, `sequence_gap` → sequence, `trigger_gap` → trigger, `exception_gap` → exception, otherwise omission): pattern = the finding's text (`O`), likely cause = its basis (`I`) for an interpretation. An entry that already exists for that step and type is reused, never doubled.
- **added_step**: the step is added to the current draft exactly as `POST /versions/{vid}/elements`, with the provenance and evidence taken from the finding: an external finding makes an `R` step whose reference is "<source title> <URL>" (its first source); a documents-vs-practice finding makes an `O` step on its passages. `step` gives what Eric chose in the Add step form (kind, label, lane, where it goes, and for a decision or approval rule-based or judgment).
- **dismissed**: needs a `note` (why), 1–1000 characters.
- Each decision writes an audit row: "Added gap finding as question" · "Added gap finding to cause library" · "Added step from gap finding" (with the "Added step" row of the step itself) · "Dismissed gap finding".
Errors: `404` ("That finding doesn't exist."); `409` "This report is finalised and can't be changed." · "This finding already has a decision." · "A rejected finding can't be used." · "Reopen this map as a new draft first: questions and steps are added to the draft." (the analysis ran on a published map and no draft exists); `422` (field `note`) "Say why you're dismissing this finding." · (field `disposition`) "Only documents-vs-practice findings go to the cause library." · "This finding isn't tied to a step, so it can't go to the cause library." · "Choose added_question, added_cause, added_step or dismissed." · (field `step`) "Choose where the new step goes." · and the Add step field errors.

### POST /api/gap-analyses/{gid}/finalise
Finalises a draft report once every kept finding and question has a decision: status `finalised`, `finalised_at` set, read-only from then on (re-running means a new analysis). Response `200`: the report. Audit row "Finalised gap report".
Errors: `404`; `409` "Decide on every finding first: <n> still open." · "Only a draft report can be finalised."

### GET /api/gap-analyses/{gid}/export
The finalised report as Markdown (`text/markdown`, attachment `gap-analysis-<mode>-<version>.md`), a fixed template:
```
# <Process> — Gap analysis: documents vs practice | external best practice
Version <label> · run <date> · finalised <date>
Advisory evidence summary: not a legal, regulatory or audit opinion.

## 1. Facts
## 2. Interpretation
## 3. Recommendation
## Rejected findings   (counts by guardrail only)
## Notes               (analysis notes, if any)
```
- Documents vs practice: **Facts** lists each difference with its severity, steps and every side's sources by name, place and stance (never a passage's words); **Interpretation** the patterns and likely causes with their basis; **Recommendation** documentation updates, SME questions and each finding's decision.
- External: **Facts** what the sources say, each source with title, link, tier, date and an excerpt of at most 25 words; **Interpretation** how the map compares (absent, or different from named steps), weak or dated evidence and the compliance note; **Recommendation** each candidate change with its decision.
- Every line carries its provenance tag (`[O]`, `[I]`, `[R]`). Role names only; the text is scanned for names on the hidden list (0 hits, or the export isn't made). Confidential terms may appear (they only restrict what is sent to web search).
Errors: `404`; `409` "Finalise the report first."

### Gap findings on a step
`GET /api/elements/{eid}` `gap_findings`: `[{"id", "analysis_id", "mode", "title", "severity", "disposition"}]` — the kept findings and questions of every analysis in the engagement that name a step with this step's key, newest analysis first.

### Master Process Map section 3 (phase P10)
"Cause library entries (pending validation)" lists the engagement's pending entries for the map's steps: `- [O] <step> · <type>: <pattern>` and the likely cause (`[I]`) or "not known yet: ask your SMEs". "Gap analyses" lists the version's finalised reports: `- <mode> · finalised <date> · <n> accepted findings: <title>; <title>` (accepted = added as a question, cause or step). The HTML map shows the same.

## Images (PRD §4 Images, §5.7.7 item 10, constraint 11) — phase P8

Images live only in the app: never in any export (Q9). Every image needs a caption, a type (B.16: `workplace_photo` · `system_screenshot` · `executed_artefact` · `illustrative_diagram` · `document_extract`) and the confirmation that faces, names, badge numbers and flight identifiers are removed or not shown. Metadata (EXIF, including GPS) is removed from the stored file. Changes are made on a draft version only (`409` "This version is published and can't be changed. Reopen it as a new draft."); start and end carry no images (`422`).

An image as returned: `{"id", "element_id", "caption", "image_type", "origin": "uploaded" | "extracted", "status": "suggested" | "kept" | "discarded", "redaction_confirmed", "source_name", "page", "created_at"}` — `source_name` and `page` for images suggested from a PDF (else `""` and `null`); captions and file names with names hidden.

### Suggested images from PDFs
When a PDF is read, each embedded picture at least 48 px on its shorter side is saved once for the source, already re-encoded without metadata (formats other than JPG, PNG and WebP become PNG), with a thumbnail. A picture found on 3 or more pages of the same PDF is a logo or header and is never saved or suggested (2026-10-28). When a draft is made or refreshed, each such picture is suggested (`origin: "extracted"`, `status: "suggested"`, caption "Image from <file>, page <n>") **once**, on the first step, decision or approval (in the order they were drafted) whose **verified** evidence cites a passage on the same page of the same PDF; not on start, end or rejected steps (2026-10-28, Eric: a flow page cited by every step had made each picture a suggestion on every step). A picture already on a step of the version, suggested, kept or discarded, isn't suggested again. On a refresh, the pictures of a step that is replaced move to the fresh step with the same key (decisions carry over). Reopen copies every image row with its decision. Open suggestions on steps that aren't rejected count in Q6 and block Publish (`suggested_image`).

### POST /api/versions/{vid}/images/discard-suggestions (2026-10-28)
Discard every open picture suggestion on the version's steps in one go (Review → Publish blocked → "Discard all suggested pictures"). No body. Response `200`: `{"discarded": 7}` (`0` when there were none). One audit row "Discarded all suggested images" with `after: {"count": n}`; each picture can still be added again by hand. Only a draft version changes. Errors: `404` ("That version doesn't exist."), `409` (not a draft).

### POST /api/elements/{eid}/images
Upload an image to a step (multipart: `file`, `caption`, `image_type`, `redaction_confirmed`). Response `201`: the image, `origin: "uploaded"`, `status: "kept"`.
- `file`: JPG, PNG or WebP, up to 10 MB and 40 million pixels, and it must open as a picture ("Choose a JPG, PNG or WebP picture." · "Pictures can be up to 10 MB." · "Pictures can be up to 40 million pixels. Save a smaller copy and upload that." · "That picture couldn't be opened. Save it again and upload the copy."). The stored copy is re-encoded with the picture's orientation applied and no metadata; a thumbnail (longest side 480 px) is stored with it.
- `caption`: 1-300 characters, one line ("Add a caption of up to 300 characters."); a name from the redaction list is refused ("The caption contains a name from your list of names to hide. Use the role instead.").
- `image_type`: one of B.16 ("Choose what kind of picture this is.").
- `redaction_confirmed`: must be true ("Confirm that faces, names, badge numbers and flight identifiers are removed or not shown.").
Errors: `404` ("That step doesn't exist."); `409`; `422` naming the field (`details.field`). An audit row "Added image".

### GET /api/elements/{eid}/images
The step's images that aren't discarded, suggested ones first, then in the order they were added. Errors: `404`.

### PATCH /api/images/{iid}
Keep or discard a suggested image, or change a caption. Request: any of `{"status": "kept" | "discarded", "caption": "…", "image_type": "…", "redaction_confirmed": true}`.
- `kept` (a suggestion): needs its caption, a type and `redaction_confirmed: true`, the same rules as an upload. `discarded` (a suggestion): hides it; its file stays for other drafts that use it. A kept or uploaded image can't go back to suggested (`422`).
Response `200`: the image. Audit rows "Kept suggested image" · "Discarded suggested image" · "Changed image caption". Errors: `404` ("That image doesn't exist."); `409`; `422`.

### DELETE /api/images/{iid}
Remove an uploaded image (`204`). A suggestion is discarded instead (`422` "Discard a suggested picture instead of removing it."). The file is deleted when no other version still uses it. An audit row "Removed image". Errors: `404`; `409`.

### GET /api/versions/{vid}/images
Every image on the version's steps that isn't discarded (rejected steps left out), in process order (the order of the steps, then as for one step), for the map's has-images marker and the walkthrough strip. Works for drafts and published versions. Errors: `404` ("That version doesn't exist.").

### GET /api/images/{iid}/file
The stored picture (`image/jpeg`, `image/png` or `image/webp`); `?size=thumb` for the thumbnail (made on first request if missing). Only the app shows it; no export links to it. Errors: `404`.

## Versions, publish and exports (PRD §3.5 versions and locking, §5.9, §7.2, §7.3) — phase P7

### GET /api/engagements/{id}/versions
Every version of the engagement, newest first (a refresh's half-built version is never listed).
Response `200`: `[{"id", "engagement_id", "label", "state", "created_at", "published_at", "published_by", "parent_version_id", "signal", "codebook_version"}]` — `state`: `draft` · `published` · `superseded`; `published_at`/`published_by` `null` for a draft; `signal` as in readiness, worked out from the sources the version was drafted from (`null` when it has none recorded). `codebook_version` (2026-10-01): the version of the mapping codebook (PRD Appendix E, `backend/app/prompts/codebook.md`) its latest draft or refresh was made with; `null` for a version made before the codebook existed. The codebook is sent with the S1, S2, S3c and S4 prompts.
Errors: `404` ("That engagement doesn't exist."). Used by: Published screen version picker, Exports screen.

### GET /api/versions/{vid}
One version with its review progress, change log and stored quality card.
Response `200`: the fields above plus `"review": {"reviewed": 8, "total": 8}` (steps; start and end don't count), `"change_log": [{"change": "confirmed", "step": "Draft load plan", "stable_key": "draft-load-plan"}]` (a published version: what was confirmed, edited, rejected or added while it was the draft, in process order, each step's last change; a step confirmed by `POST …/accept-remaining` counts as `confirmed` (2026-10-29, DECISIONS 86); `[]` for a draft) and `"quality_card"` (the card as `GET …/quality-card`, or `null` if never worked out). Names hidden. Since 2026-10-19 (Eric approved, deep review item 4) also `"acceptance": {"drafted": 9, "confirmed": 6, "edited": 2, "rejected": 1, "unreviewed": 0, "added": 2}`: how much of Claude's draft Eric kept, from the steps' review status (start and end don't count). `drafted` = the steps Claude drafted = `confirmed` (kept as drafted) + `edited` + `rejected` + `unreviewed`; `added` = the steps Eric added himself (status `added`, or recorded as "Added step" in this version's audit log, so an added step he later rejected still counts as his). A reopened draft carries the earlier version's decisions with its steps, so its counts include them. Since 2026-11-27 (DECISIONS 114) also `"removed_sources": ["SOP section 4.pdf"]`: the file names (names hidden) of sources deleted after this version was drafted from them; a refresh rebuilds the draft from the sources there are now and empties it; `[]` when none. Review shows "Needs a refresh." with the names on a draft that has any.
Errors: `404` ("That version doesn't exist."). Used by: Published screen, Review banner.

### GET /api/versions/{vid}/next-steps (2026-10-28)
What is left before a draft can be published, as an ordered to-do list in plain words (Review → "What to do next"; Eric: "not sure what I need to do when"). Worked out from exactly the blockers a refused publish lists, so the two never disagree. Response `200`:
```json
{"ready_to_publish": false,
 "steps": [
  {"key": "fix_map", "title": "Fix 2 problems on the map", "detail": "These must be fixed before publishing. Each opens its step.",
   "count": 2, "bulk": 0, "items": [{"message": "Decision \"Special loads OK?\" needs at least two labelled exits; it has 1.", "element_id": "…"}]},
  {"key": "review_steps", "title": "Review 14 steps", "detail": "Confirm, edit or reject each one, or accept the 12 that need nothing fixed as drafted.",
   "count": 14, "bulk": 12, "items": []},
  {"key": "pictures", "title": "Keep or discard 7 suggested pictures", "detail": "Pictures found in your PDFs. Discard them all if none helps.",
   "count": 7, "bulk": 7, "items": []}]}
```
- `steps` in this order, each only when it has something to do: `fix_map` (lint failures and the failing checks Q1, Q2, Q7, Q8, Q9; `items` one per problem, `element_id` where it is about one step), `check_steps` (unreviewed steps the verifier found only partly supported; `items` one per step), `merges` (pending merge decisions), `review_steps` (unreviewed steps; `bulk` = how many "Accept remaining" would confirm), `pictures` (open picture suggestions; `bulk` = the same count). With nothing left: `ready_to_publish: true` and one step `{"key": "publish", "title": "Publish the map", "detail": "Every check is green.", "count": 0, "bulk": 0, "items": []}`.
- Names hidden. Errors: `404` ("That version doesn't exist."), `409` ("Only a draft has steps left before publishing.").

### POST /api/versions/{vid}/accept-remaining (2026-10-28)
Confirm, as drafted, every step, decision and approval of a draft still waiting for review, on the whole map or one phase (Eric: reviewing one by one "felt like a wall"). Request (optional): `{"phase_id": "…"}`. Steps that need individual attention are left for Eric and listed: one the verifier found only partly supported (`needs_check`) and one a map check fails on (a lint failure naming it). Response `200`:
`{"accepted": 12, "skipped": [{"element_id": "…", "label": "Special loads OK?", "reason": "Fix the map problem first: Decision \"Special loads OK?\" needs at least two labelled exits; it has 1."}]}` (reasons: "Only partly supported: check its evidence first." · "Fix the map problem first: <message>"). Confirmed steps are locked like any confirmed step (constraint 8). One audit row "Accepted remaining steps as drafted" with `after: {"count": n, "element_ids": […], "phase_id": … | null}`; the lint report is refreshed. The published change log lists each of those steps as `confirmed` (DECISIONS 86). Errors: `404` ("That version doesn't exist."), `409` (not a draft), `422` ("That phase isn't in this version.", `details.field: "phase_id"`).

### POST /api/versions/{vid}/publish
Publish the current draft. Request: none.
- Refused with `409 PUBLISH_BLOCKED` (message "This draft can't be published yet: n things to fix.") unless the quality card's hard checks all pass; `details.blockers` lists each one: `[{"type": "unreviewed_element" | "needs_check" | "pending_merge" | "suggested_image" | "lint_failure" | "quality_check", "id": "…", "element_id": "…" | null, "message": "…"}]` — one per unreviewed step, per step needing a check, per pending merge, per suggested image, per lint failure, and per other failing check (Q1, Q2, Q7, Q8, Q9; `id` is the check ID). Names hidden.
- On success `200`: the version as `GET /api/versions/{vid}`: `state: "published"`, the next published label (`v1.0` first, then `v1.1`, `v1.2` …), `published_at` now, `published_by` the owner's name from Settings, the quality card and change log stored. The earlier published version becomes `superseded`. Published versions never change (every review endpoint answers `409`). An audit row "Published version".
Errors: `404`; `409` "Only the current draft can be published." (a published or superseded version).

### POST /api/versions/{vid}/reopen
Reopen the latest published version as a new draft. Request: none. Response `201`: the new draft as `GET /api/versions/{vid}`.
- A deep copy of the published map: phases, steps, lines, RACI, evidence links, constraints, AI flags, validation questions, image rows (files shared) and its sources. Confirmed, edited and added steps carry over as `confirmed` (locked); rejected steps stay rejected. Label: the next published number and "draft" (`v1.0` → `v1.1 draft`); `parent_version_id` the published version. Its claims, gap analyses and audit rows stay with the published version. Refreshing it keeps its label. An audit row "Reopened as new draft".
Errors: `404`; `409` "Only the latest published version can be reopened." · "There is already a draft. Review or refresh it instead."

### GET /api/versions/{vid}/export/{fmt}
Download an export of a published version; `fmt`: `md` (Master Process Map, §7.3) · `json` (graph JSON with the quality card) · `csv` (RACI) · `html` (the single-file offline map). Response `200`: the file (`text/markdown`, `application/json`, `text/csv`, `text/html`, UTF-8) with `Content-Disposition: attachment; filename="load-control-v1-0-master-map.md"` (`…-graph.json`, `…-raci.csv`, `…-map.html`). Role names only; no images, verbatim quotes or names; rejected steps left out; the stored quality card printed at the top. Since 2026-10-06 (K3) the Master Process Map follows PRD v1.11 §7.3 in full: section 1 adds **Stories** (SME-worded labels, story type, source and anchor; never the quote) and **Strengths as stated (preserve)**; section 2 adds a **View** column (both · as done · as documented), **Two views: as done and as documented** (each view's steps, those only in it, and its "not described" connectors), **Work type and know-how** (work type with proposed/confirmed per step; knowledge risk and dominant ASHEN category per decision point), **Official vs lived** (steps with both accounts and how the views differ on owner, threshold, time or trigger; steps with the official account only) and **Glossary of SME terms**; section 3 starts with **Preserve / Improve** (by capability dimension) and **Reality gaps by gap class** (from finalised documents-vs-practice analyses, with the stated reason) and ends with **Disposition and value** and **System records** ("Not used in this engagement." while those optional modules are off, decision A). Every heading is always printed, with a plain line when empty. The HTML map has the same sections, draws **both views** (As done, then As documented; "not described" connectors dashed), and each step's details add View and Work type. An audit row "Exported md" (etc.); the guided path's **Exports** step is done once anything was exported.
- **Draft map (2026-10-28, Eric: see the whole picture before reviewing):** a draft can be downloaded as `html` only, with the filename `…-v0-1-draft-map.html`. It is the same single-file map with its quality card as it is now, a stamp at the top, "Draft: not reviewed, not published. n of N steps reviewed. Nothing in it is validated yet.", and a **Review** row in each step's details ("Not reviewed yet", "Confirmed", "Edited", "Added"). The header says "not published yet · not validated yet" (a published map names who validated it). Audit row "Downloaded draft map" (it doesn't mark the Exports step done). `md`, `json` and `csv` stay for published versions. In every HTML map (draft or published) the view that draws more steps comes first, As done on a tie, as on Review; a view with no steps says why (DECISIONS 80).
- **Graph roles (`json`):** the `roles` list holds only the roles the map uses: a step's lane, a RACI letter or a decision's decider (2026-10-31, DECISIONS 92). An engagement's other roles, for example those copied by "Map another flow", are left out, as the HTML map and the RACI already do.
- **RACI columns (`csv`):** Step, Kind, Lane, Provenance, then one column per role in lane order, each cell that role's letters (`A?` for a contested Accountable). Kind is written as on the HTML map: Activity, Decision, Approval (2026-10-30, DECISIONS 90; before, the stored value in lower case).
- **Other flows (2026-10-30, Eric; DECISIONS 87):** when the draft set claims or questions aside as about another flow (DECISIONS 81, 83), the `md` and `html` Facts say so in one line under the source registry: "6 claims and 1 question in these sources are about another flow, so they are kept off this map." (singular "1 claim … is … so it is kept off this map."). Counts only: the claims and questions themselves stay in the app (`GET …/outside-flow`). No line when nothing was set aside. `json` and `csv` are unchanged.
Errors: `404` (version, or unknown `fmt`: "Choose md, json, csv or html."); `409` "Publish a version with a green quality card first." (a draft asking for `md`, `json` or `csv`, or a published card that isn't green).

## Review (PRD §4 Review, §5.6–§5.8) — phase P5

### GET /api/elements/{eid}
One step with everything the detail panel shows (PRD §4: every element response carries these fields, so the panel renders without extra calls).
Response `200`: the element exactly as in the graph (`id, stable_key, kind, label, lane_role_id, phase_id, time, complexity, kpi, decision, handoff, provenance, r_reference, source_state, divergence_types, constraints, k_risk, ai_flag, confidence, confidence_breakdown, needs_check, review_status, account_summary, practice_described, variants, view_membership`), plus `answers` (2026-10-01, PRD §3.12.10 rule 6, §5.7.7 4d, acceptance criterion 66): the verified interview answers the step was translated from, `[{"quote", "account_type": "official" | "lived" | "unclear", "account_cue", "stated_reason", "variation_condition", "frequency", "source_id", "segment_id", "anchor", "question_id": "M2.4" | null, "question": "How long did each part take, …"}]` (cue, reason, condition and frequency — how often an exception, variation or workaround happens, X1 2026-10-06, "" when not stated — are the SME's words, each found in the cited passage; the question is the guide question the passage answers). In the app only; never in any export. Since 2026-10-01 (C2b, PRD §3.12.6, §5.7.7 4b–4c) also `know_how` and `stories`, worked out from the interview's checked items and the steps S3c linked them to:
- `know_how` (decisions, approvals and complex steps — the knowledge disclosure points — otherwise `null`): `{"kdp_type": "decision" | "judgment", "ashen": {"artefacts": [item], "skills": [...], "heuristics": [...], "experience": [...], "natural_talent": [...]}, "knowledge_risk": "high" | "medium" | "low" | "unknown", "risk_reason": "plain sentence", "cadence": "daily" | … | null, "received": [str], "attended": [str], "wanted": [str], "communicated_via": [str]}`; each item `{"text", "quote", "role", "source_id", "segment_id", "anchor"}` (role: the speaker's role, never a person; natural talent at role level only).
- `stories`: `[{"label", "fragment_type", "signifiers": [the SME's own words], "frequency", "single_account": true, "quote", "source_id", "segment_id", "anchor"}]`, in the order told; kept when told once.
- `work_type_cues` (2026-10-01, V3, §5.7.7 4a): the quoted cues behind the work type with where they are, `[{"quote", "source_id", "segment_id", "anchor"}]` (the same cues as `work_type_basis`, with anchors; names hidden); `[]` when the step is not classified.
And:
```json
{"version_id": "…", "lane_role_name": "Load controller", "phase_name": "Plan",
 "decider_role_name": "Load controller",
 "evidence": [{"segment_id": "…", "source_id": "…", "source_name": "interview_transcript.txt",
               "source_kind": "interview_transcript", "stance": "supports", "anchor": "06:40",
               "verified": true, "quote": "I build the preliminary plan…", "note": ""},
              {"segment_id": null, "source_id": "…", "source_name": "sop_RP-02.docx",
               "source_kind": "sop", "stance": "silent", "anchor": "", "verified": false,
               "quote": "", "note": ""}],
 "raci": [{"role_id": "…", "role_name": "Captain", "letter": "A", "contested": true,
           "sources": [{"source_name": "interview_transcript.txt", "source_kind": "interview_transcript", "anchor": "12:10"}]}],
 "image_count": 0, "gap_findings": []}
```
- `evidence`: the graph's evidence in the same order, each with its source's file name and the verbatim `quote` (for the in-app highlight; quotes never leave the app); silent sources have `segment_id: null` and no quote.
- `raci[].sources`: the passages behind that RACI entry (for a contested `A?`, the competing sources and anchors).
- `lane_role_name`, `phase_name`, `decider_role_name`: `""` when there is none.
- `image_count`: images on the step that aren't discarded (images arrive in P8). `gap_findings`: see Gap analysis → Gap findings on a step (P10).
- **Panel section 12, Discrepancies** (P13b, 2026-10-14; decision in DECISIONS.md): while the Reality views switch is on, the panel reads the step's X codes and the confirmed intent on it from the version's Reality snapshot (`GET /api/versions/{vid}/reality`: `codes` whose `element_ids` hold the step, and `intents` whose `step_keys` hold its key), fetched once per version and shared with the Reality screen, so the codes and figures are the same in both. The element response itself is unchanged.
- Names on the hidden list are replaced by roles in every text, including quotes and file names.
Errors: `404` ("That step doesn't exist."). Used by: Review detail panel (P5).

### POST /api/elements/{eid}/confirm · /reject · /restore (phase P6)
Review a step. Request: none. Response `200`: the element exactly as `GET /api/elements/{eid}` (with its new `review_status`).
- **confirm**: an unreviewed step (`draft`) becomes `confirmed`. A step already `confirmed`, `edited` or `added` stays as it is (nothing changes, no audit row). A `rejected` step must be restored first (`409` "This step is rejected. Restore it before confirming it.").
- **reject**: any step that isn't rejected becomes `rejected` (reversible; the map shows it faded, lint leaves it out).
- **restore**: a `rejected` step goes back to `draft` (`409` "Only a rejected step can be restored." otherwise).
- Confirmed, edited and added steps are **locked**: no pipeline run (refresh) ever writes to them.
- Only a draft version can change: `409` "This version is published and can't be changed. Reopen it as a new draft." otherwise.
- Start and end come from the scope card: `422` "Start and end come from the engagement's trigger and end point; change them on Setup."
- Each change writes an audit row (`Confirmed step`, `Rejected step`, `Restored step`, with the status before and after) and refreshes the stored lint report.
Errors: `404` ("That step doesn't exist."), `409`, `422`. Used by: Review panel actions and keyboard (P6).

### PATCH /api/elements/{eid} (phase P6)
Edit a step (the edit form and the table view's inline edits). Every field is optional; only the fields sent change.
Request:
```json
{"label": "Draft load plan", "kind": "activity", "lane_role_id": "…",
 "work_min": 20, "wait_min": 0, "duration_text": "~20 min, T-120 to T-90", "complexity": "M",
 "kpi": "Plan issued by T-90",
 "decision": {"mechanism": "rule_based", "decider_role_id": "…", "rule_or_threshold": "…", "escalation": "…"},
 "handoff": {"in": "Load forecast", "out": "Plan for approval"},
 "constraints": [{"text": "…", "cause_type": "single_point_knowledge", "is_key": true, "provenance": "O"}],
 "k_risk": "…",
 "ai_flag": {"component": "perception", "input": "…", "output": "…", "handoff": "…", "basis": "rule_based_automate_candidate"},
 "raci": [{"role_id": "…", "letter": "R", "contested": false}]}
```
Response `200`: the element as `GET /api/elements/{eid}`, with `review_status: "edited"` (an `added` step stays `added`).
Field rules (the same ones the edit form, the table view and Add step use; PRD §5.7.6):
- `label` 1–120 characters on one line; `kind` activity, decision or approval; `lane_role_id` one of the engagement's roles.
- `work_min`, `wait_min` 0–10,000 or `null`; `duration_text` ≤ 200 characters; `complexity` `L`, `M`, `H` or `null`; `kpi`, `handoff.in`, `handoff.out` ≤ 300; `rule_or_threshold`, `escalation`, `k_risk` ≤ 500.
- Decisions and approvals must be `rule_based` or `judgment` (constraint 7); `decider_role_id` one of the engagement's roles or `null`.
- `constraints` replace the list: text 1–300 characters, `cause_type` from B.9 or `null`, `provenance` O, I or R.
- `ai_flag` (or `null` to remove it): component B.11, input, output and handoff required (≤ 300), basis B.12; a judgment step can never be an automation candidate (constraint 7).
- `raci` (optional here, or `PUT …/raci`): roles of the engagement, letters R, A, C, I; at least one A, and several A's only when all are marked contested; activities need exactly one R.
- No text may contain a name on the engagement's hidden-names list (constraint 10): "…contains a name from your list of names to hide. Use the role instead."
- A rejected step must be restored before it is edited (`409`); a published version can't change (`409`); start and end come from Setup (`422`).
Errors `422` name the field (`details.field`, for example `"label"`, `"raci"`, `"ai_flag.basis"`). An audit row "Edited step" records each changed field before and after; the stored lint report is refreshed. Used by: Review edit form and table view (P6).

### PUT /api/elements/{eid}/raci (phase P6)
Replace a step's RACI. Request: `[{"role_id": "…", "letter": "A", "contested": false}]`. Same rules as `raci` above; response and effects as `PATCH`. Entries that stay (same role and letter) keep the passages behind them. Used by: Review edit form (P6).

### PUT /api/elements/{eid}/work-type (2026-10-05, V3b; PRD §4 Review, §3.12.4, §5.7.7 4a, criterion 54)
Confirm or change a step's work type (the panel's Work type section). Request: `{"work_type": "complex", "constraint_type": "enabling", "confirm": true}`.
- `work_type`: clear · complicated · complex · chaotic · confused (B.29; `not_classified` can't be chosen: "Choose the kind of work this step is."). `constraint_type` (B.30) is optional: left out, it follows the work type (clear rigid, complicated governing, complex enabling, chaotic absent, confused none); sent, it must be a B.30 value or `null`. `confirm` must be `true` (`422`, `details.field: "confirm"`).
- Only steps (activity, decision, approval) of a draft version; a rejected step must be restored first (`409`); published (`409`); start and end (`422`).
- The step's `work_type_status` becomes `confirmed`. **Confirming the proposed type** (same work type and constraint type) leaves the step's review status as it is. **Changing it** is Eric's edit: the step becomes `edited` (an `added` step stays `added`), so it is locked like any edit.
- A confirmed work type is kept through refresh even when the step itself was not yet reviewed: the fresh run's step with the same key takes Eric's work type, constraint type and `confirmed` status.
- A complex or chaotic step is never an automation candidate (constraint 7): an AI flag with an automation basis (`rule_based_automate_candidate`) is removed, and a decision or approval marked `rule_based` becomes `judgment` (criterion 55: complex steps are judgment steps). Both are listed in the audit row.
- The work-type question for the step ("Work type not clear") is marked answered.
- Audit row "Confirmed work type" or "Changed work type" with `work_type`, `constraint_type`, `work_type_status` (and any removed flag or changed mechanism) before and after; the stored lint report is refreshed.
Response `200`: the element as `GET /api/elements/{eid}`. Errors `404`, `409`, `422` (`details.field`). Used by: Review panel 4a (Confirm · Change).
The edit form (`PATCH`) follows the same rule: an AI flag with an automation basis on a complex or chaotic step is refused (`422`, `details.field: "ai_flag.basis"`).

### PUT /api/elements/{eid}/paper-decider · PUT /api/elements/{eid}/system-of-record · PUT /api/versions/{vid}/edges/{edge_id}/data-move (2026-11-25; PRD §3.20, DECISIONS 110)
Eric's record of who decides on paper, each step's system of record and how data moves at a handoff. Draft versions only (`409` "This version is published and can't be changed. Reopen it as a new draft."). None of these edits the step: its review status stays as it is, and a refresh keeps them (the fresh step with the same key takes them). Each change writes an audit row ("Recorded decider on paper", "Recorded system of record", "Recorded how data moves"). Never filled by AI.
- **Decider on paper** (decisions and approvals only, `422` "Only a decision or approval has a decider."). Request `{"status": "named", "role_id": "…", "segment_id": "…"}` (B.58): `named` needs one of the engagement's roles (`422`, field `role_id`); `segment_id` is optional and must be one of the step's checked passages from a document (not an interview) (`422`, field `segment_id`: "Choose one of the document passages this step cites."); left out, the value is shown "not cited". `{"status": "not_named"}`: no document names a decider. `{"status": null}` clears it. Response `200`: the element as `GET /api/elements/{eid}`, with `paper_decider` `{status, role_id, segment_id}`, `paper_decider_role_name`, `paper_decider_anchor` (source name and place; "" when not cited) and `paper_decider_hint`: "The documents name a different decider. Record a Different role discrepancy?" when the role differs from the decider in practice (the decider, or the lane when none) and the version's kept Reality snapshot has no D12 discrepancy on the step; "" otherwise. Nothing is created.
- **System of record** (steps only). Request `{"status": "system", "role_id": "…"}` (a role marked as a system; `422`, field `role_id`), `{"status": "other", "other": "Weighbridge log"}` (1–80 characters, spaces collapsed; a name on the list of names to hide is refused: "Name the role, not the person.") or `{"status": "none"}` (paper or memory) (B.59); `null` clears it. Response `200`: the element, with `system_of_record` `{status, role_id, other}` and `system_role_name`.
- **How the data moves** (a handoff only: a line between two steps in different lanes; `422`, field `edge_id`). Request `{"data_move": "re_keyed"}` (B.57: system_interface · re_keyed · email_spreadsheet · paper · verbal) or `null` (not known). Response `200`: the line as in the graph JSON, with `data_move`.
- **The graph JSON** gains, on each element, `paper_decider` and `system_of_record` (null when not recorded), and on each line `data_move` (null = not known). A refresh keeps `data_move` on a line whose two steps survive it (by stable key; DECISIONS 111). The step panel's Data section suggests "System interface" where a system trace (`GET …/system-traces`, stance supports) records the receiving step; it is sent only when Eric clicks it.

### The SOP register and the process owner (2026-11-25; PRD §3.20, DECISIONS 110)
- **`PATCH /api/sources/{sid}`** also takes, for a source of kind `sop` or `manual` (`422`, field named: "Only an SOP or a manual has an owner role, an updater and review dates."): `title` (the SOP's own title, ≤ 200 characters; "" = the file name), `owner_role_id` (one of the engagement's roles; choosing one also writes the role's name into `owner`, so the source list in exports reads it), `owner` (another role's name, ≤ 80 characters; clears `owner_role_id`), `owner_checked` (true: Eric confirmed a typed owner is a role), `updated_by_role_id` or `updated_by_other` (the same kind of choice), `last_reviewed` and `review_due` (`YYYY`, `YYYY-MM` or `YYYY-MM-DD`; "" clears), and `controlled_copy_known: false` (back to "not known"). Sending `controlled_copy` marks it as set (`controlled_copy_set`). A name on the list of names to hide in `owner`, `updated_by_other` or `title` is refused: `422` "Name the role, not the person." The source JSON gains `title`, `owner_role_id`, `owner_checked`, `updated_by_role_id`, `updated_by_other`, `last_reviewed`, `review_due` and `controlled_copy_set`. An owner typed before this register existed is kept as it is, with `owner_checked: false`, never converted.
- **`GET /api/engagements/{eid}/sop-register`** → `200` `{"counts": {"sops", "without_owner", "without_updater", "overdue", "uncontrolled"}, "entries": [{"source_id", "title", "kind", "owner", "owner_status", "updated_by", "version_date", "last_reviewed", "review_due", "controlled", "overdue", "older"}]}`, names hidden. `owner_status`: `role` · `other` (typed and checked) · `check` (typed before, shown "check: is this a role?") · `none`. `controlled` is `null` (not known) until Eric sets it, unless it was already `true`. `overdue`: the review due date (to the end of its month or year) has passed; the Compass also applies its own 24-month rule. The same SOP twice (same title, ignoring case): the older one is `older: true` and left out of `counts`. The Sources screen line: "n SOPs · n without an owner · n with nobody to update them · n review overdue · n uncontrolled". `404` engagement.
- **Process owner in the scope**: `PATCH /api/engagements/{eid}` takes `process_owner_role_id` (one of the engagement's roles, or `null`; `422`) or `process_owner_other` (another role's name, ≤ 80 characters; a name to hide: `422` "Name the role, not the person."); one clears the other. The engagement JSON gains `process_owner_role_id`, `process_owner_other` and `process_owner` (the name shown, "" when not named). A role in use as an SOP owner or updater or as process owner can't be removed (`409`, naming why). A hand-off pilot's `process_owner` is read into `compass.process_owner` (and the preview's `pilots[].process_owner`) and only offered on Setup; it is never set without Eric.
- **Leadership** (`GET /api/versions/{vid}/leadership`) gains `summary`: `{"process_owner", "steps", "decisions", "approvals", "handoffs", "roles", "rework_loops", "work_min", "wait_min", "timed_steps", "systems", "handoffs_known", "handoffs_manual", "off_system_steps", "no_record_steps", "steps_differing", "links": {"steps", "handoffs", "rework_loops", "systems", "handoffs_manual", "off_system", "no_record"}}`. Steps, handoffs and rework loops are counted as the phases count them. A figure that can't be counted is `null`, never 0: times when no step has one; `systems` until a step has a system of record (distinct systems: a system role, or another system's name ignoring case and spaces); `handoffs_manual` (re-keyed, email or spreadsheet, paper, verbal) until a handoff has how its data moves; `off_system_steps` (D6) and `no_record_steps` (D11) while the Reality views are off; `steps_differing` (PRD §3.20 deviation share). `links` are the steps behind each figure.
- **compass-return** gains `sop` findings (one per SOP or manual, newest only, `SOP-nn`, see PRD §3.20) and one `process_summary` finding: `ref` the pilot, `relates_to` [pilot, cluster], `topic` `way_of_working`, `process_owner` when named, `metrics` with only what could be counted, figure "11 steps, 6 handoffs", detail "Counted on the published map: …" plus "Times recorded on n of m steps." when not every step has one; grade Indicated.

### Batch 1 of the four-app review (2026-11-26, DECISIONS 113)
- **`GET /api/versions/{vid}/compass-readiness`** → `200` `{"version_id", "version_label", "state", "items": [{"key", "text", "done", "total", "complete", "screen"}]}`: what each question of the executive committee still lacks in this version's return file, by fixed rules. Keys in order: `on_paper` ("Decider named in the documents: recorded on n of m decisions and approvals"; left out with no decision or approval), `systems`, `data_moves` (left out with no handoff), `times`, `sop_owners` ("SOP owners and updaters: both recorded for n of m SOPs and manuals", plus "; n owners to check"), `uncited` ("Steps citing no SOP or manual: n of m"; `complete: null`, shown for information), `process_owner`, and one `differences` per comparison where this engagement at this version is the other unit ("Differences from Arden: n not classed or kept yet"). `complete: null` means nothing to fill; `screen` is the nav key where it is recorded. Read only: it never blocks `GET …/compass-return`. `404` version.
- **`GET /api/engagements/{eid}/sop-register`** gains `map`: `{"version_label", "steps", "uncited", "uncited_ids"}` on the map being worked on (the draft, else the latest published version), or `null` with no map: the steps none of whose checked, non-silent passages comes from an SOP or manual. The Sources screen shows "On the current map (v1.0): 2 of 11 steps cite no SOP or manual."
- **Eric's own probes**: `GET /api/engagements/{eid}/probes` → `[{"id", "text", "about"}]` in the order added; `POST` `{"text": "one per line", "about": "Step 2, build-up planning"}` → `201` the whole list (each non-empty line one probe, spaces collapsed; all or nothing; at most 60 per engagement); `PATCH /api/probes/{pid}` `{"text"?, "about"?}` → the probe; `DELETE /api/probes/{pid}` → `204`. Each text one line of up to 300 characters, `about` up to 80; refused (`422`, field named) for a banned word or a name on the list of names to hide, in the guide editor's words. Audit "Added interview probes" · "Edited interview probe" · "Removed interview probe". The guide (`GET …/interview-guide`) gains `own_probes`, shown beside it as "Your probes"; a probe is never a question of the guide, a claim, a step or a source, and is never sent to Claude or put in a download. `404` engagement or probe.
- **Question bank 1.1**: follow-up probes on L4 (who signs off on paper and who decides in practice; whether there is a written instruction and who owns and updates it), M3.1 (which system holds the record) and M3.3 (how it reaches the next role). No question, ID or minute changes. Templates and guides print them; `bank_version` reads `1.1`.
- **Unit**: the screens say Unit (a country, station, asset or business unit) and Compare units; the field and file key stay `country`. The printable comparison pages keep their wording until Eric approves new screenshots.

### Batch 2 of the four-app review (2026-11-26, DECISIONS 113)
- **A lane's Capability Compass role**: the engagement's `compass` link gains `roles` (`[{"ref": "RL-014", "title", "cluster_ref"}]`, the hand-off's `roles[]` as received; absent before) and the hand-off preview gains the same `roles`. `PATCH /api/roles/{rid}` takes `compass_role_ref` (one of those refs, or `null` to unlink; anything else `422` "Choose one of the roles in the Capability Compass hand-off."); roles and the graph's `roles[]` gain `compass_role_ref`. In the compass-return file, a `step` finding whose lane is linked adds that ref to its `relates_to`.
- **What checks a handoff**: `PUT /api/versions/{vid}/edges/{edge_id}/data-move` takes `{"data_move"?, "check"?}`; a field left out is left as it is. `check` is one line of up to 200 characters (spaces collapsed; "" clears; a name on the list of names to hide is refused: "Name the role, not the person."). Lines in the graph gain `data_check` ("" when not recorded); a refresh keeps it with how data moves. The panel shows what moves (`information_payload`, as drafted) and what checks it.
- **The Workbench step file**: `GET /api/versions/{vid}/export/workbench` → `…-workbench-steps.csv` (published versions with a green card, as the other exports): a byte-order mark, then the columns Engagement key, Pilot, Step code, Step, Kind, Lane role, Compass role, Phase, Work type, Rule or judgment, Work min, Wait min, System of record, Stage, Stage order (the last two since 3 December 2026, DECISIONS 131: the common step's stage name and its position among the locked stages, filled for steps drafted on common steps and empty otherwise); one row per step on the map, role names only. Audit "Exported workbench".
- **Review table view**: "Show the data fields" lists every step with the decider named in the documents, the system of record and how data moves at each handoff, saved as soon as one is chosen (the same three `PUT` routes); read only where the version can't change.

### POST /api/versions/{vid}/elements (phase P6)
Add a missing step (Eric's own, never an AI claim).
Request: `{"kind": "activity", "label": "Check fuel figures", "lane_role_id": "…", "after_element_id": "…", "provenance": "O", "segment_ids": ["…"], "r_reference": "", "mechanism": "judgment"}`.
- **From hidden work (R8, 2026-10-08; PRD §5.6 Variants tab):** `"system_activity": {"log_id": "…", "activity": "Manual weight override"}` with provenance `O` stands in for `segment_ids` (passages may still be added). The activity must be one Eric confirmed as hidden work in an imported log of this engagement, recorded in at least 5 cases (`422`, field `system_activity`: "Choose an activity you confirmed as hidden work in one of this engagement's logs." · "That activity is recorded in fewer than 5 cases."). The step is created as below and, in the same change, the activity's alignment row becomes a confirmed match to the new step (by stable key), so the step's evidence is the system trace (`GET …/system-traces`); the audit row "Added step" names the log and activity.
Response `201`: the element as `GET /api/elements/{eid}`, with `review_status: "added"` (locked).
- **Placement:** the step goes after `after_element_id` (any step or the start, not the end). The first outgoing line of that step that stays on the main path (not `no`, `reject`, `rework` or `exception`) now points at the new step, and a `sequence` line runs from the new step to where that line used to go. Without such a line, a `sequence` line joins them. The new step takes that step's phase. The layout is worked out afresh on the next `GET …/layout`.
- **Provenance:** `O` needs at least one passage (`segment_ids` from this engagement's sources; each becomes a verified "supports" evidence link) — "Pick the passage this step comes from." — or a hidden-work activity (`system_activity`, R8); `R` needs a reference (`r_reference`, 1–500 characters) — "Type the reference this recommended step comes from."; `I` is refused ("Choose Observed (with a passage) or Recommended (with a reference).").
- **RACI and decision rights:** the lane's role becomes Accountable (and Responsible for an activity; the decider for a decision or approval). `mechanism` (`rule_based` or `judgment`, default `judgment`) classifies a decision or approval (constraint 7). Everything else is added with Edit.
- Field rules as `PATCH /api/elements/{eid}` (name, kind, lane, no hidden names). Source state `not_assessed` and no confidence: the step wasn't compared across sources. An audit row "Added step".
Errors: `404` version or step; `409` published version; `422` naming the field (`after_element_id`, `segment_ids`, `r_reference`, …). Used by: Review Add step and "Add as step from this passage" (P6).

### POST /api/versions/{vid}/edges · PATCH · DELETE /api/versions/{vid}/edges/{edge_id} (phase P6)
Add, change or remove a line between two steps. Request (POST; PATCH sends any of them): `{"from": "…", "to": "…", "kind": "no", "label": "Outside limits"}`. Response: `201`/`200` `{"id", "from", "to", "kind", "label"}`; DELETE `204`.
- Both ends are steps of this version; no line into the start or out of the end, no line from a step to itself, no second line with the same ends and kind.
- `kind` from B.8 (`sequence`, `yes`, `no`, `approve`, `reject`, `rework`, `exception`); `label` up to 60 characters, required on every line leaving a decision or approval (constraint 6: every exit labelled); no hidden names.
- Audit rows "Added line", "Changed line", "Removed line"; the lint report is refreshed. Only a draft version changes (`409`).
Errors: `404` ("That line doesn't exist."), `409`, `422`. Used by: Review edit form and Add step (P6).

### GET /api/versions/{vid}/questions · PATCH /api/questions/{qid} (phase P6)
The validation questions for the offline SME session (PRD §5.7.10).
`GET` response `200`: `[{"id", "element_id", "element_label", "phase_id", "phase_name", "question", "reason", "status"}]` in the order they were written (step questions in process order, then every gap Claude raised). `reason`: contested · documented_only · inferred · partial_support · low_confidence · gap · gap_analysis (added from a gap finding, P10) · work_type (2026-10-01, C2: a decision or approval whose kind of work no quoted cue shows, "Work type not clear") · information (2026-10-01, C3: information a step passes on that no step receives, or receives from no step, "Information flow") · sequence (2026-10-01: a line resting only on the order of mentioning, "Order not stated") · not_described (2026-10-01: a "not described" connector, "Not described"). Order: step questions in process order, then every gap Claude raised, then the `work_type` questions, then the translation's `sequence` and `not_described` questions. `status`: open · answered. Names hidden.
`PATCH` request `{"status": "answered"}` (or `"open"` to reopen); response the question. Audit rows "Marked question answered" / "Reopened question". Only a draft version changes (`409`).
Errors: `404` ("That version doesn't exist." / "That question doesn't exist."), `409`, `422`. Used by: Review Questions tab (P6).

### GET /api/versions/{vid}/merge-proposals · POST /api/merge-proposals/{mid}/decision (phase P6)
Steps Claude thought might be one step described differently (PRD §5.7.10 Merge decisions, §9 assumption 8).
`GET` response `200`:
```json
[{"id": "…", "proposed_label": "Load and return LIR", "similarity": 0.86, "decision": "accepted",
  "decided_at": "…", "element_id": "…",
  "groups": [{"label": "Load aircraft", "kind": "activity", "lane_role_name": "Ramp",
              "element_id": null,
              "claims": [{"text": "Ramp loads the aircraft in about forty minutes.",
                          "source_name": "interview_transcript.txt", "anchor": "21:50",
                          "quote": "Ramp loads the aircraft, forty minutes or so"}]}]}]
```
- `decision`: `pending` (below 0.80: the steps are still separate and wait for Eric) · `accepted` (merged; at 0.80 or above this happened when drafting) · `rejected` (kept separate) · `split` (a merge undone).
- `element_id`: the merged step while the proposal is accepted; each group's `element_id`: that step while they are separate (else `null`). Claims show the claim text, source, anchor and quote; names hidden.
`POST` request `{"decision": "accepted" | "rejected" | "split"}`; response the proposal as in the list.
- **accepted** (Accept merge, from `pending` or `rejected`): the separate steps become one step named `proposed_label` in the first one's place: claims and evidence joined, lines re-pointed (loops onto itself and duplicates dropped), questions moved; its source state is worked out again from the joined evidence; it is marked Needs check and has no confidence until the next refresh works it out.
- **rejected** (Keep separate, from `pending`): nothing on the map changes.
- **split** (from `accepted`): the merged step goes back to its separate steps as drafted (label, kind, lane, claims), one after the other in its place; each step's evidence becomes the passages its own verified claims cite, as supporting it (the stances were judged against the joined step), divergences found between the joined descriptions are cleared, and each needs a check and has no confidence until the next refresh.
- A step that has been reviewed (confirmed, edited, added or rejected) is never merged or split (`409` "One of these steps has already been reviewed. Change it with Edit, Reject or Add step instead."). Keep separate on a merge in place is refused (`409` "These steps are merged. Use Split to separate them again."), and so is Split on steps that aren't merged (`409` "Only merged steps can be split."). The same decision again changes nothing. Audit rows "Accepted merge" / "Kept steps separate" / "Split merged step"; lint refreshed. Only a draft version changes.
Errors: `404` ("That merge proposal doesn't exist."), `409`, `422`. Used by: Review Merge tab (P6); pending ones block publishing (P7).

### GET /api/versions/{vid}/audit (phase P6)
The version's audit log, newest first.
Response `200`:
```json
[{"id": "…", "at": "2026-09-27T10:02:11.123456+00:00", "actor": "Eric", "action": "Confirmed step",
  "target_type": "element", "target_id": "…", "target_label": "Draft load plan",
  "before": {"review_status": "draft"}, "after": {"review_status": "confirmed"}}]
```
`target_label`: the step's current label (names hidden), `""` when the target no longer exists. Errors: `404` ("That version doesn't exist."). Used by: Review Audit tab (P6).

### GET /api/versions/{vid}/capability-notes
Strengths to preserve and weaknesses to improve, as the interviews named them (2026-10-01, C3, PRD §3.12.10 rule 10): `[{"kind": "strength" | "weakness", "dimension": "skillset" | "ways_of_working" | "systems" | "process" | "structure", "text", "cause_type": B.9 | null, "steps": [labels], "quote", "source_id", "segment_id", "anchor"}]`. A weakness linked to a step is also a constraint on it, with its cause type. Names hidden. Errors: `404`.

### GET /api/versions/{vid}/coverage
What the interviews covered and what still needs asking (2026-10-01, C4, PRD §3.12.8, criterion 50, A.8). Worked out on request from the version's checked interview claims and items (claims with an account type, and the stories, know-how, terms and decision information) and its As done view; nothing is sent to Claude.
```json
{"version_id": "…",
 "dimensions": {"trigger": {"status": "missing", "evidence_count": 0, "note": ""},
                "official_vs_lived": {"status": "covered", "evidence_count": 1,
                                      "note": "Both accounts on 1 step: Load and return LIR"}},
 "follow_up_questions": [{"dimension": "kpis", "question_id": "M7.1",
                          "question": "How do you know this went well — what's measured, and who looks at it?",
                          "about": ""}],
 "probes": [{"question_id": "F2", "question": "You mentioned previously that “…”. How do you manage that today, and where do you see the biggest risk?",
             "quote": "…", "source_id": "…", "anchor": "05:52", "speaker_role": "Ramp"}]}
```
- `dimensions`, in this order: `trigger` · `end_point` · `step_spine` · `handoffs` · `decisions_and_criteria` · `approvals` · `exceptions` · `raci` · `work_and_wait_time` · `kpis` · `artefacts` · `know_how` · `stories` · `official_vs_lived` · `sme_terms`. `status`: `covered` · `thin` · `missing`.
- **The rule** for most dimensions: `evidence_count` is the number of checked interview claims or items for it; 0 is `missing`, 1 is `thin` (one mention), 2 or more is `covered`. What counts: trigger claims (`trigger`); interview evidence on the steps that lead to an end (`end_point`); step claims (`step_spine`); hand-off claims (`handoffs`); decision and threshold claims (`decisions_and_criteria`); approval claims (`approvals`); exception claims and claims with a variation condition (`exceptions`); RACI claims and claims naming an accountable role or a decider (`raci`); duration claims and claims stating a time (`work_and_wait_time`); KPI claims (`kpis`); know-how items in the artefacts category (`artefacts`); SME terms (`sme_terms`).
- **Special rules:** `step_spine` is at most `thin` while a line of the As done view rests only on the order of mentioning or is a "not described" connector. `know_how`: the decisions and approvals of the As done view with at least one know-how item; all of them `covered`, some `thin`, none `missing` (`evidence_count`: know-how items). `stories`: one each of went well, went badly and surprise is `covered`, some `thin`, none `missing` (`evidence_count`: stories). `official_vs_lived`: `covered` when at least one step has both an official and a lived account, else `missing` (`evidence_count`: steps compared).
- `note`: what the count is made of, in plain words (step labels, never names); `""` when there is nothing to add.
- `follow_up_questions`: for each `thin` or `missing` dimension, the question bank's question for it, word for word, with its ID (trigger M2.1 · end point M2.5 · step spine M2.2 · hand-offs M3.3 · decisions M4.3 · approvals M7.2 · exceptions M2.6 · RACI M4.4 · time M2.4 · KPIs M7.1 · artefacts M7.4 · know-how M4.8 · official vs lived M6.2 · SME terms M0.2); for `know_how` one per decision without know-how and for `stories` one per kind not yet told (M5.1 went well · M5.2 went badly · M5.3 surprise). `about`: the step (or, for the step spine, the lines) it is about, or `""`. In dimension order. These feed the Follow-up guide (C5).
- `probes` (2026-10-01, C4c, Appendix F F2, A.10): reflective probes that quote an SME back to themself, `[{"question_id": "F2", "question": "You mentioned previously that “The weakness is the paper loading report; it gets lost or arrives late”. How do you manage that today, and where do you see the biggest risk?", "quote", "source_id", "anchor", "speaker_role"}]`. One per distinct verified interview quote that carries a constraint, a weakness or a stated reason, word for word as S1 checked it (only a final full stop or semicolon is dropped where it meets the bank's wording), at most 20 words: a longer quote is left out, never cut, unless it carries a stated reason, which is then played back instead (S1 found it word for word), names hidden, in the order the interviews were read. `source_id` and `speaker_role` say whom to ask.
Errors: `404` ("That version doesn't exist."). Used by: the Interview screen (coverage) and the Follow-up guide (C5).

### GET /api/versions/{vid}/exceptions?view=done|documented (X2, 2026-10-06; Eric's request; PRD §3.7 S4 exception paths, §3.12.10 rule 2, Appendix F M3.2, M3.4, M5.s2, constraint 9)
How much of the process is exception handling, rework and workarounds, per view (default `done`, what people actually do). Deterministic, no AI, read-only (never changes the map), names hidden; facts from the map's structure and the SME's own words only:
`{"view", "summary": {"steps", "usual_steps", "exception_steps", "variation_steps", "off_usual_share", "routes", "rework_loops", "workarounds", "extra_handoffs", "frequency_stated"}, "steps": [{"element_id", "label", "route": "usual" | "exception" | "variation", "workaround": bool, "condition"}], "routes": [{"id", "kind": "exception" | "variation", "from_element_id", "from_label", "condition", "element_ids": [], "labels": [], "lanes": [], "exits": [{"kind": "rejoins" | "loops_back" | "ends", "element_id", "label", "edge_label"}], "handoffs", "frequency", "stated_reason"}], "loops": [{"from_element_id", "from_label", "to_element_id", "to_label", "label"}], "workarounds": [{"element_id", "label", "lane", "condition", "stated_reason", "frequency", "basis": "stated_reason" | "story"}], "questions": [{"question_id": "M5.s2", "wording", "about"}]}`.
- **Steps** (start and end left out; rejected steps left out). `usual`: reached from the start over forward lines (rework and loop-back lines never count) without taking an exception exit (`no`, `reject`, `exception`) or entering a variation step; a `no` exit counts as usual where the decision's other exit leads into a variation step (the variation is the condition; "No" is the normal case, e.g. "Busy wave?"). `variation`: a step whose verified lived claim states a variation condition ("on a busy wave"), and steps reached only through one. `exception`: every other step. `condition`: the SME's variation condition, or the label of the exit that leads into the exception route.
- **Routes**: one per line from a usual step into a non-usual step, with the steps reached from there before the usual route again (in order), their lanes, and how the route ends: `rejoins` (a line back into the usual route), `loops_back` (a rework or loop-back line), `ends` (the end of the process). `handoffs`: the extra hand-overs one pass of the route adds: lane changes on entering and along it, plus one for leaving when any exit returns to another lane (each case takes one exit). `frequency` and `stated_reason`: the SME's words from the route steps' verified claims (or a story told about them), "" when not stated.
- **Loops**: every rework line, and every reject line that goes back to a step leading to it.
- **Workarounds**: steps where a verified lived claim gives the SME's reason for working that way and the step is a variation or practised only, or where a story of type `workaround` is told about the step.
- **Questions**: for each route and workaround with no stated frequency, the bank's M5.s2 ("How often does something like that happen?") with `about` naming it. Also fed into the Follow-up guide (rule 7: one more list in the turn, from the As done view).
- `summary.off_usual_share` = (exception + variation steps) ÷ steps, rounded to 2 places; 0 for a map with no steps.
Errors `404` (version), `422` (view). Used by: Review **Exceptions** lens (the line under each step, one short word: "Usual route", "Exception", "Variation" or "Workaround"; the condition is on the line into the step); Registers **Exceptions and workarounds** (X3).

### GET /api/versions/{vid}/lane-boundaries (C8, 2026-10-06; PRD F.4 L5, F.6 F1 and F4, criterion 76)
Where the interviews describe teams' activities overlapping or falling between them, per step of the map (deterministic, names hidden, never changes the map): `[{"element_id", "label", "kind": "shared_delivery" | "gap" | "boundary", "responsible", "consulted": [], "note", "question_ids": []}]`, in process order.
- `responsible` is the step's lane role, the one Responsible the map keeps (constraint 5); `consulted` the other roles the step's checked claims name as doing the work (aliases resolved to the role).
- `gap`: a claim answering L5 or F1 says the activity falls between teams ("nobody", "no one", "neither", "falls between", "not clear who", "no owner"); `shared_delivery`: the claims name more than one role doing the work; `boundary`: a claim answers L5, F1 or F4 without either.
- `note`: plain words, e.g. "Shared delivery: Ramp also take part. One Responsible (Load controller), the others Consulted; confirm with the teams."
These findings also feed the Follow-up guide (rule 7, one more list in the turn: F4 "On “<step>”, how does your team work with <role>? It sounds like both show up together." for shared delivery; F1 "Going back to where we left off, could you help me separate the activities managed by <role> versus <role>?" otherwise; "your team" is the interviewee's and the other role is the first of the step's Responsible and Consulted roles that isn't the interviewee's). Errors `404`. Used by: Registers, **Lane boundaries** (C8).

### Emerging themes (C7b, 2026-10-06; PRD Appendix E tier 3, §3.12.9 rule 3, criterion 58)
Patterns across the interviews' stories that fit no existing category, proposed by S3c (task 3 of `S3c_worktype` v2) and checked by the app before they are kept: a short plain name (one line, up to 80 characters), at least **two different stories** behind it, a one-sentence basis, no banned (blaming) word and no name on the hidden-names list; a theme with the same name as one already there is not proposed again. Proposed themes are replaced at each draft or refresh of that version; themes Eric accepted, renamed or dismissed are never touched by a re-run (constraint 8). They never change the map.

#### GET /api/engagements/{id}/themes
`[{"id", "version_id", "theme", "basis", "status": "proposed" | "accepted" | "dismissed", "note", "fragments": [{"claim_id", "text", "quote", "fragment_type", "source_id", "anchor"}], "created_at"}]`: the proposed themes of the current map (draft, else latest published) and every theme Eric has decided, oldest first; names hidden. `404` (engagement).

#### PATCH /api/themes/{tid}
`{"status": "accepted" | "dismissed" | "proposed", "theme"?: "new name", "note"?: "…"}`. Accept (optionally renamed), dismiss, or put back to proposed. A new name follows the same rules as a proposed one (`422`, `details.field: "theme"`); `note` up to 500 characters on one line. Response `200`: the theme; audit row "Accepted emerging theme" / "Dismissed emerging theme" / "Renamed emerging theme" / "Reopened emerging theme" with before and after. Errors `404`, `422` (`details.field`).
Used by: Registers, **Emerging themes** (C7b).

### GET /api/versions/{vid}/validation-pack (C6, 2026-10-06; PRD Appendix F.7, criterion 75)
The validation session pack as a Markdown file (`text/markdown; charset=utf-8`, `Content-Disposition: attachment; filename="validation-pack-v0.1.md"`), for a session with the SME alongside the draft map. Deterministic; nothing is sent to Claude; names hidden; no banned words. In this order:
1. **Walk the As done view**: "Is this how it actually happens?", then the As done view's steps in process order with their lane role, and its "not described" gaps ("Between "A" and "B": not described").
2. **Dissent round, then assent round**: the two F.7 questions.
3. **Contrast without evaluation**: up to three steps where the views differ — a step whose owner, threshold, time or trigger differs between the views first, then steps only the documents describe, then steps only the interviews describe — each with "As done: …" and "As documented: …" side by side and "What do you make of the difference?"; if none, the pack says so.
4. **Preserve / improve check**: the interviews' strengths ("Of these strengths, which must we keep?") and weaknesses ("Of these weaknesses, which matter most?") from the capability notes; if none, the two open questions instead.
5. **Open validation questions**: the version's open questions, each with the step it is about.
A footer: "Process Map Studio · <process> <version label> · enter the outcomes as edits on the Review screen". Errors: `404` ("That version doesn't exist."). Used by: Review screen, **Download validation pack** (C6).

### GET /api/versions/{vid}/stories (P9u, 2026-10-07; PRD §3.12.2, §5.4 Registers "Stories", criterion 59)
Every story fragment the interviews told on this map, in the order told, for the Registers **Stories** list: `[{"label", "fragment_type": B.31, "signifiers": [], "frequency", "single_account": true, "quote", "source_id", "segment_id", "anchor", "steps": [labels]}]` (the same fields as a step's stories in `GET /api/elements/{eid}`, plus the labels of the steps S3c linked it to; a story linked to no step is listed with `steps: []`). Kept when told once (§3.12.9 rule 2). Names hidden; quotes stay in the app (never exported verbatim). Read-only. Errors: `404`.

### GET /api/versions/{vid}/glossary
The SME terms the interviews use (2026-10-01, C2b, PRD §3.12.2, A.8): `[{"term": "re-trim", "plain_meaning": "…", "steps": ["Approve deviation"], "source_id": "…", "segment_id": "…", "anchor": "24:10"}]` in the order first heard; each term was found in its passage (C1). Names hidden. Errors: `404`. Used by: the panel and the Registers screen (V3).

### GET /api/versions/{vid}/outside-flow
Claims about another flow (2026-10-28; DECISIONS 81): claims that passed every check but describe a different flow from the one the engagement maps, so S2 kept them off the map (status `outside_flow`, B.18). Response `200`:
```json
{"items": [{"id": "…", "claim_text": "Cargo acceptance verifies pieces, weight and dimensions.",
            "claim_type": "activity", "source_id": "…", "source_name": "manual.pdf",
            "anchor": "p. 1", "passage_available": true, "segment_id": "…"}],
 "questions": [{"question": "What happens to cargo that fails security screening?",
                "source_id": "…", "source_name": "manual.pdf", "anchor": "p. 1",
                "passage_available": true, "segment_id": "…"}],
 "total": 2}
```
`claim_text`, `question` and `source_name` have names on the redaction list replaced by roles; `anchor` and `segment_id` as in the rejected-claims register. Oldest first. `total` counts claims and questions.
**Questions** (2026-10-29, DECISIONS 83): the reading's open questions (S1 unknowns) cover the whole document. When drafting set claims about other flows aside, S5 sets aside an unknown whose passages are all ones no step of this map uses (its evidence and its claims' passages), deterministically: it is not one of the map's validation questions and is listed here. An unknown with no passage, or one pointing at a passage the map uses, stays a question; with no claims set aside nothing moves.
A draft that set anything aside ends its job message with " n claims and m questions about other flows set aside: see Outside this flow." (only the parts that aren't zero) and its summary has `outside_flow` and `outside_flow_questions` (counts).
Errors: `404 NOT_FOUND`.
Used by: Review → workbench tab "Outside this flow (n)", shown only when `total > 0` (Open passage; Add as step from this passage on a draft).

### GET /api/versions/{vid}/rejected-claims
The rejected-claims register (PRD §3.8 G12): claims that failed a check and never reach the map.
Response `200`:
```json
{"items": [{"id": "…", "claim_text": "The plan takes 30 min.", "source_id": "…",
            "source_name": "interview_transcript.txt", "anchor": "08:12",
            "reason": "number not found in cited text: 30", "guardrail": "G5", "stage": "S1",
            "passage_available": true, "segment_id": "…"}],
 "total": 1, "scrub_count": 1, "instruction_like_count": 1}
```
- `claim_text` and `source_name` have names on the redaction list replaced by roles.
- Since 2026-10-01 (C1) the register also lists the interview's stories, know-how items, SME terms, decision-information items and capability notes that failed a check (for a story its label, for a term "term: meaning", for decision information the decision). A term not found in the cited passages fails G4 ("term not found in cited text"). The draft summary's `verified` counts them too when they pass.
- `anchor` and `segment_id`: the first cited passage that exists; `""` and `null` when none does (`passage_available: false`, e.g. G3 "cites a passage that wasn't provided").
- `guardrail`: B.20 (`G3` passage · `G4` quote · `G5` number or role · `G6` verifier · `G10` redaction).
- `scrub_count`: names Claude used that were replaced by roles, across all claims of the version. `instruction_like_count`: passages in the engagement's sources that looked like instructions and were treated as data.
Errors: `404` ("That version doesn't exist."). Used by: Draft screen (rejected-claims list, P3), Review workbench (P5).
