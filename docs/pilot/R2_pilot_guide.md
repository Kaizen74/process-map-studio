# R2 pilot: one stage of your own SOP

*Process Map Studio, 2 December 2026. A step-by-step guide for Eric. It runs on your own computer, with your own key; the SOP never leaves your computer except to Claude, as with every draft.*

## What the pilot measures

| Measure | Target |
|---|---|
| Cost of the draft | under about US$1.50 |
| Your time, from Create draft map to every step reviewed | about 15 minutes |
| Items in the review queue | at most 20 |
| Steps on the map for the pilot stage | at most 15 |
| Lanes | at most 6 |
| Steps without a lane | 0 |

## Before you start (about 10 minutes)

**1. Update the app.** Follow "Update to the latest version" in the README. Success: the app starts as usual, and Settings shows both a **Drafting model** and a **Reading model**.

**2. Run the live check on the fictional sample.** It tests the three new instructions (proposing common steps, matching facts to them, building the map in your step order) with the real Claude model. It sends only the fictional load-control sample, never your documents. In a terminal, in the app's folder:

```
cd backend
../.venv/bin/pytest -m live -s tests/live/test_live_spine.py
```

On Windows, the second line is `..\.venv\Scripts\pytest -m live -s tests/live/test_live_spine.py`.

Success looks like this at the end: `1 passed`, and a table where all seven lines say **pass** (P1, F1 to F6). It prints the cost of the check: a small amount, because the sample is only a few pages. If any line says **FAIL**, stop and send me the table (it holds only labels and counts from the fictional sample). Don't run the pilot until the check passes.

## The pilot

**3. Settings.**
- **Model:** Drafting model `claude-opus-5-5`, Reading model `claude-sonnet-5-5` (the defaults).
- **AI spending:** set **Most to spend on one draft (US$)** to `2`, then **Save spending limit**. The app then refuses a draft estimated above US$2.
- **AI usage:** write down the **All time** input and output tokens shown now.
- In the **Anthropic Console** (console.anthropic.com → Cost), note today's spend so far.

**4. Create the engagement.** On Engagements, **New engagement**, with an **Engagement name** for your pilot unit, then **Create engagement**.

**5. Add the SOP.** On **Sources**, add the SOP. Open it, and under **What to read in this document** mark the sections of your pilot stage **Read**, sections you only want to refer to **Reference only** and everything else **Leave out**. Then **Save what to read**. Success: "Saved. The next draft reads only the sections marked Read."

**6. Role list.** On **Setup**, under **Role list**:
- either **Import role families from Org Modeling…** (choose your unit's return file and tick the families that are lanes),
- or add the roles yourself under **Roles and lanes** (role names only, never people's names).

Then tick **Lanes from this list only**. Aim for at most 6 lanes for the pilot stage.

**7. Stages and common steps.** On **Setup**, under **Stages and common steps**:
- **Add stage** for your pilot stage, with **Starts when** and **Ends when** filled in.
- Add its common steps: type them, or use **Ask Claude to propose steps…**, choose the SOP, **Propose steps**, then tick the ones you agree with and **Add the n ticked steps**. At most 15 steps.
- Check the order and the kind of each step (activity, decision, approval), then **Lock and give codes**. Success: each step shows its code (S-01, S-02 and so on).

**8. Draft.** On **Draft**, note the **Estimated cost** line, then start a stopwatch and **Create draft map**. Success: the stages run through to the end and the draft summary appears. If drafting stops, the screen says where. **Try again** carries on from there without reading the SOP again. Note that it happened.

**9. Review.** On **Review**:
- Work through the **Review queue**, top to bottom. Each item has **Open the step** or **Go to Common steps**.
- Then, under **What to do next**, use **Confirm the remaining n steps…**.
- Fix anything **What to do next** still lists, for example a decision with only one exit. Stop the stopwatch when it says there is nothing left but **Publish the map**.

**10. Write down the results** in the table below.

## Results to send me (numbers and yes or no only)

The SOP is restricted, so please send only this table: no step names, quotes or screenshots of the map.

| Measure | Your result |
|---|---|
| Live check: all seven lines pass? (yes or no) | |
| Estimated cost shown before drafting (US$) | |
| Real cost of the draft (Anthropic Console, after minus before, US$) | |
| Tokens used by the draft (AI usage, after minus before: input, output) | |
| Your time, Create draft map to nothing left but Publish (minutes) | |
| Did drafting stop and need Try again? (yes or no) | |
| Items in the review queue at the start | |
| Common steps you locked | |
| Steps on the map | |
| Common steps with no evidence yet | |
| Groups of facts that fit no common step | |
| Lanes on the map | |
| Steps without a lane | |
| Quality card, Stage limits: pass? | |
| Validation questions | |
| Rejected claims | |
| Did the map follow your step order? (yes, mostly, or no) | |
| Anything that felt wrong, in your own words (no SOP text) | |

## What happens next

I record the results in DECISIONS. If a target is missed, I propose the change that addresses it, with a recommendation, before building anything.
