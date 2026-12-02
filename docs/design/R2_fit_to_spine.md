# R2: Fit evidence to the common steps (design for approval)

*Process Map Studio, 1 December 2026. Release R2 of the spine-first plan you approved (DECISIONS 116). Nothing here is built yet. Once you approve, each part goes into the PRD and API_CONTRACT.md before it is built, as R1 did.*

## What R2 changes, in one paragraph

Today a draft reads every passage and lets Claude invent the steps, their order and the lanes. That gave 126 steps and 27 lanes for Section 04 and cost about US$10. In R2, an engagement with a locked stage drafts differently:
- The steps come from your locked common steps (R1a).
- Claude reads only the sections you ticked (R1b), with a cheaper "reading model", and says which common step each fact belongs to.
- The lanes come from your role list (R1d).
- The stronger "drafting model" only fills gaps: the exits of each decision, who does what, and times.

You then review at most 20 items instead of every step.

Engagements without a locked stage keep drafting exactly as today.

## The pilot target (from the approval)

Section 04, Accept & Secure, at SIN:
- under about US$1.50;
- about 15 minutes of your time;
- at most 20 review items;
- at most 15 steps and 6 lanes;
- no step without a lane.

It is measured on your machine with your key; the SOP never leaves it except to Claude, as today.

## How a draft runs in spine mode

"Spine mode" means the engagement has at least one locked stage. It is shown on the Draft screen: "Drafting on your common steps: 2 stages, 23 steps".

| Step | Today | In spine mode | Model |
|---|---|---|---|
| Read the files | Unchanged | Unchanged | (none, OCR only) |
| Pull out the facts (S1) | Every passage of every document | Only the sections marked Read. Each fact also names the common step it belongs to (`S-07`), or "none" | Reading model |
| Grounding checks (G3–G5) | Unchanged | Unchanged: passage sent, quote found, numbers and roles found | (none) |
| Group into steps (S2) | Claude invents steps and lanes | **No AI for documents.** Facts are grouped by their step code. Interview facts are matched to a step code by one short call. Lanes come from the role list only | Reading model (interviews only) |
| Facts that fit no step | Become new steps | Become **candidates** (see below). Never a step by themselves | (none) |
| Compare sources (S3) | Unchanged | Unchanged | Reading model |
| Independent check (S3b) | Every step | **By risk:** every decision and approval, plus a 10% random sample of the other steps. The sample is fixed per version, so a refresh checks the same ones | Reading model |
| Work type (S3c) | Unchanged | Unchanged | Reading model |
| Build the map (S4) | Claude decides the order | **The order is your common step order.** Stages become the map's phases. Claude fills only each decision's exits, RACI, times and constraints. It is still built in parts when large (DECISIONS 115) | Drafting model |
| Plain words, questions (S4b, S5) | Up to 4–6 questions per phase | At most 15 questions in all, ranked, each tied to a step code | Drafting model |

Instruction files that change get new versions:
- S1 document becomes v6. It gains a `<steps>` block and a `step_code` field.
- S4 becomes v5. It gains a "keep this order" paragraph.
- A new `S2_fit` v1 matches interview facts to steps.

The old wording stays in use for engagements not in spine mode, as a second file. Each new version is locked (G13) and needs a live evaluation with your key before it is used (the drift sentinel).

### Steps with no evidence yet

A common step that no ticked passage describes is **not drawn**: it would have no evidence, and every step on the map must have some (constraint 1, lint L2). Instead it is listed under **"No evidence yet"**: "S-09 Issue the cargo receipt: no passage in the sections read describes it." It is also a review item and becomes an interview question. When a later source describes it, the next refresh draws it.

### Candidates

Facts that fit no common step are grouped by the section they come from. Each group is offered once:
- **A new common step** (added at the end of the stage, with the next code);
- **Detail of a step** (kept as L4 evidence on the step you choose, never drawn as a box);
- **Out of scope** (kept in the rejected-claims register with that reason).

Nothing reaches the map without your choice.

## Models, cost and caching (Settings)

- **Two models in Settings:**
  - **Drafting model:** today's setting, default `claude-opus-5-5`.
  - **Reading model:** new. The default I recommend for the pilot is Sonnet 5.5. Haiku 5.5 is cheaper; the live evaluation decides.
  - Both work in mock mode.
- **Price list:** it has no price yet for Sonnet 5.5 or Haiku 5.5. I will add them from Anthropic's published prices and note the date, as for the others.
- **Cost per stage** is shown on the Draft summary (reading, checking, building) and in the AI usage list. The spending limit works as today.
- **Prompt caching:** the parts repeated in every call of a draft (instructions, common steps, role list) are cached, so later parts of the same draft cost less. The AI usage list shows the cached tokens and what they saved. I will verify the SDK's caching options against the installed version (1.8.0) before building, as the project rules require.

## Caps become hard limits (spine mode only)

| Cap | Today | In spine mode |
|---|---|---|
| Steps per stage | Warn above 25 steps per map | At most 15. Already true, because a stage holds at most 15 common steps |
| Lanes per stage | Warn above 6 lanes per map | **Blocks publishing** above 6 lanes in any stage. The quality card says which stage, and suggests merging lanes or splitting the stage |
| Stages (L2 overview boxes) | (none) | **3 to 7.** Above 7 blocks publishing; fewer than 3 is a warning. R1a currently allows 12 stages: I propose lowering that to 7 |

Constraint 18 ("warn, not block") stays as it is for engagements not in spine mode.

## Review by exception

One **Review queue** of at most 20 items, ranked by impact:
1. decision rights unclear (competing Accountable roles);
2. a role conflict between sources;
3. a common step with no evidence yet;
4. a candidate group;
5. a step the independent check marked partial;
6. a fact with low confidence.

Each item opens the step it is about. Rejected claims become a count, with a link to the register.

**Constraint 8 stays as it is.** Every step still needs your review before publishing. After you have dealt with the queue, one button, **Confirm the remaining n steps**, confirms the steps that raised no item. It is a deliberate act by you, logged per step, so constraint 8 is not changed.

## Questions

S5 keeps at most 15 questions in spine mode, ranked like the review queue, each tied to a step code and, where one fits, a question-bank ID. Putting them into the unit's interview guide is R4.1, as planned.

## Keep the reading when a later stage fails

Today a failure deletes the whole draft, so Try again reads everything again and pays again. In R2, the draft is kept, marked **"Stopped at Building the map"**, with its checked facts. **Try again** restarts from the stage that stopped. This applies to every engagement, not only spine mode. Nothing half-built is ever shown as a map: a stopped draft can't be reviewed or published, only retried or deleted.

## How it is built and tested (increments)

| Increment | What | Main tests |
|---|---|---|
| R2a | Reading model setting, model routing per stage, prompt caching, cache tokens in AI usage, prices added | Settings tests; mock calls record which model each stage used; README updated (installing and configuring changes) |
| R2b | Spine-mode draft: S1 document v6 with step codes, S2 by code (and `S2_fit` for interviews), steps from the spine, phases from stages, lanes from the list, "No evidence yet", candidates | A new fictional fixture, "Belmar acceptance SOP" with two locked stages: at most 15 steps per stage, 0 without a lane, planted traps (a fact naming a code not in the spine, a quote not found, a fact that fits nothing); the existing golden baselines G1–G11 unchanged, because the sample has no locked stage |
| R2c | S4 v5 on the spine order; verification by risk; hard caps; quality card lines | The order equals the common step order; a seeded 10% sample stays the same across a refresh; a stage with 7 lanes blocks publishing |
| R2d | Review queue (at most 20), Confirm the remaining steps, questions capped at 15 | The fixture gives at most 20 items, ranked as above; nothing is confirmed without the button |
| R2e | Keep the reading on failure; Try again from the stopped stage | A failure at Building the map re-runs only that stage, with no new S1 calls recorded |
| Pilot | Live runs on your machine with your key: Section 04 Accept & Secure at SIN | Cost, time, review items, caps; recorded in DECISIONS |

Each increment runs the full checks (14 of 14), is committed and pushed, and gets a short report. R2a, R2d and R2e change screens, so I'll send screenshots of those for your approval where a visual baseline changes.

## Decisions for you

| # | Decision | My recommendation |
|---|---|---|
| E1 | **One engagement holds a unit's whole value stream; each stage is a phase of its map.** The viewer already focuses one stage at a time (R0), and caps apply per stage. The alternative is one engagement per stage, which keeps maps smaller but multiplies engagements, sources and versions | Yes: one engagement per unit and value stream, stages as phases |
| E2 | **A common step with no evidence yet is listed, not drawn** | Yes |
| E3 | **Review by exception keeps constraint 8,** using "Confirm the remaining steps" | Yes |
| E4 | **Reading model default: Sonnet 5.5** for the pilot; switch to Haiku 5.5 only if the live evaluation shows it holds quality | Yes |
| E5 | **Stages capped at 7** (R1a allowed 12) | Yes |
| E6 | **Verification by risk in spine mode** (decisions, approvals and a 10% sample), changing G6 for spine mode only | Yes |
| E7 | **Keep the reading when a stage fails, for every engagement** | Yes |

Reply "approved" to accept all the recommendations, or name the ones you want changed. I'll then start with R2a.
