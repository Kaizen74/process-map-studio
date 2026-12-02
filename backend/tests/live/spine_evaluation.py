"""The R2 live evaluation (DECISIONS 128): what a real Claude run of the fictional sample on common
steps must show before the pilot relies on the new instructions (SP_propose v1, S2_fit v1,
S4_assemble v5). Pure scoring over what the API returned, so the same scorer is tested offline on
the mocked run (`tests/unit/test_live_spine_evaluation.py`) and used live
(`tests/live/test_live_spine.py`).

Checks:
- P1 Claude proposes between 3 and 15 steps for a stage, each with a quote, no hidden name;
- F1 every step on the map is a common step (no step invented);
- F2 a common step no passage describes is not drawn ("Brief the captain");
- F3 the main path follows the common step order (each pair of consecutive common steps on the
  map is joined by a line);
- F4 every step sits in a lane from the role list;
- F5 the quality card's Stage limits check passes (at most 6 lanes a stage, at most 7 stages);
- F6 the review queue holds at most 20 items.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

STEPS = {"activity", "decision", "approval"}
HIDDEN_NAMES = ("Priya", "Nair")
MAX_PROPOSED, MIN_PROPOSED, MAX_QUEUE = 15, 3, 20


@dataclass(frozen=True)
class Check:
    code: str
    name: str
    passed: bool
    detail: str


def proposal_check(proposal: Mapping[str, Any]) -> Check:
    steps = list(proposal.get("steps", []))
    quoted = all(any(e.get("quote") for e in s.get("evidence", [])) for s in steps)
    named = [s["name"] for s in steps if any(n in s["name"] for n in HIDDEN_NAMES)]
    ok = MIN_PROPOSED <= len(steps) <= MAX_PROPOSED and quoted and not named
    detail = (f"{len(steps)} steps proposed, {proposal.get('left_out', 0)} left out by the checks"
              f"{'' if quoted else '; a step without a quote'}"
              f"{'; a hidden name: ' + ', '.join(named) if named else ''}.")  # fmt: skip
    return Check("P1", "Claude proposes checked steps", ok, detail)


def map_checks(
    graph: Mapping[str, Any],
    order: Sequence[str],
    missing: str,
    role_ids: set[str],
    card: Mapping[str, Any],
    queue: Mapping[str, Any],
) -> list[Check]:
    """`order`: the common step names in order; `missing`: the one no passage describes."""
    steps = [e for e in graph["elements"] if e["kind"] in STEPS]
    invented = [e["label"] for e in steps if e["label"] not in order or not e.get("code")]
    drawn = {e["label"]: e["id"] for e in steps}
    lines = {(e["from"], e["to"]) for e in graph["edges"]}
    on_map = [name for name in order if name in drawn]
    unjoined = [f"{a} → {b}" for a, b in pairwise(on_map) if (drawn[a], drawn[b]) not in lines]
    laneless = [e["label"] for e in steps if e.get("lane_role_id") not in role_ids]
    limits = next((c for c in card["checks"] if c["id"] == "Q13"), None)
    return [
        Check("F1", "Every step is a common step", not invented,
              "None invented." if not invented else "Invented: " + ", ".join(invented)),
        Check("F2", "A step with no evidence is not drawn", missing not in drawn,
              f"{missing}: {'drawn' if missing in drawn else 'not drawn'}."),
        Check("F3", "The main path follows the common step order", not unjoined,
              f"{len(on_map)} common steps on the map; "
              + ("each joined to the next." if not unjoined
                 else "not joined: " + "; ".join(unjoined))),
        Check("F4", "Every step is in a lane from the role list", not laneless,
              "All in a listed lane." if not laneless else "Not: " + ", ".join(laneless)),
        Check("F5", "Stage limits", bool(limits) and limits["status"] == "pass",
              limits["detail"] if limits else "No Stage limits check on the card."),
        Check("F6", "At most 20 review items", queue["total"] <= MAX_QUEUE,
              f"{queue['total']} items: " + ", ".join(i["kind"] for i in queue["items"]) + "."),
    ]  # fmt: skip


def cost_usd(rows: Sequence[Mapping[str, Any]], prices: Mapping[str, tuple[float, float]]) -> float:
    """An upper bound: every token sent at the standard input price (cached ones cost less)."""
    total = 0.0
    for r in rows:
        price_in, price_out = prices.get(r["model"], (0.0, 0.0))
        sent = r["input_tokens"] + r.get("cache_read_tokens", 0) + r.get("cache_write_tokens", 0)
        total += (sent * price_in + r["output_tokens"] * price_out) / 1_000_000
    return round(total, 2)


def render(checks: Sequence[Check], calls: Mapping[str, int], usd: float, models: str) -> str:
    lines = [
        "# R2 live evaluation (fictional sample, common steps)",
        "",
        f"Models: {models}. Cost (upper bound): US${usd:.2f}.",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
        *[f"| {c.code} {c.name} | {'pass' if c.passed else 'FAIL'} | {c.detail} |" for c in checks],
        "",
        "Calls per stage: " + ", ".join(f"{s} {n}" for s, n in sorted(calls.items())) + ".",
    ]
    return "\n".join(lines) + "\n"
