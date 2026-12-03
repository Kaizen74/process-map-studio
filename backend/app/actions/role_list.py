"""A role list per unit (PRD §3.21, R1d; API_CONTRACT.md → A role list per unit; DECISIONS 121).

Lanes come from a list: typed on Setup or imported from the unit's Org Modeling return file, each
lane carrying its role family (RF-nn), the same code in every unit. With lanes from the list only,
a draft never makes a lane from a phrase; each unknown phrase is listed once for Eric to map to a
lane, which keeps it as the lane's other name and places the waiting steps of the current draft.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.actions import redaction
from app.actions.engagements import ENGAGEMENT_MISSING, FAMILY_REF, ROLE_MISSING, actor_name
from app.config import AppConfig
from app.db import session_scope
from app.domain.result import Err, ErrorKind, Ok, Result
from app.domain.role_list import (
    FamiliesApplied,
    FamiliesIn,
    FamiliesPreview,
    FamilyLane,
    FamilyPreview,
    LanesIn,
    PhraseChoice,
    PhraseView,
    RoleListView,
    TakenTitle,
)
from app.repositories import audit
from app.repositories import elements as map_repo
from app.repositories import engagements as engagements_repo
from app.repositories import role_list as repo
from app.repositories import versions as versions_repo
from app.services import grounding

Sessions = sessionmaker[Session]

PHRASE_MISSING = "That phrase isn't listed any more."
CHOOSE_LANE = "Choose a lane, or dismiss the phrase."
NOT_ORG_MODELING = "That isn't an Org Modeling return file (compass-return 1.x from org-modeling)."
NO_FAMILIES = "The file has no role families."
CHOOSE_FAMILY = "Choose at least one role family."
NAME_THE_WORK = "Name the work, not the person."
TITLE_LIMIT = 80  # a lane's other names are one line of up to 80 characters


def _invalid(field: str, message: str) -> Err:
    return Err(ErrorKind.VALIDATION, message, {"field": field})


# --- The role list ---------------------------------------------------------------------------


def _view(session: Session, engagement_id: str, placed: int | None = None) -> RoleListView:
    draft = versions_repo.current_draft(session, engagement_id)
    unplaced = (
        {e.stable_key for e in map_repo.elements(session, draft.id) if e.lane_role_id is None}
        if draft
        else set()
    )
    shown = []
    for p in repo.phrases(session, engagement_id):
        if p.status == repo.DISMISSED:
            continue
        waiting = (
            sum(k in unplaced for k in p.step_keys) if draft and p.version_id == draft.id else 0
        )
        shown.append(PhraseView(id=p.id, phrase=p.phrase, status=p.status, role_id=p.role_id,
                                waiting=waiting))  # fmt: skip
    shown.sort(key=lambda p: (p.status != repo.OPEN, -p.waiting, p.phrase.casefold()))
    roles = engagements_repo.list_roles(session, engagement_id)
    return RoleListView(
        lanes_from_list=repo.lanes_from_list(session, engagement_id),
        families_linked=sum(1 for r in roles if r.family_ref),
        phrases=shown,
        placed=placed,
    )


def get_role_list(sessions: Sessions, engagement_id: str) -> Result[RoleListView]:
    with session_scope(sessions) as session:
        if not engagements_repo.exists(session, engagement_id):
            return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)
        return Ok(_view(session, engagement_id))


def set_lanes(
    config: AppConfig, sessions: Sessions, engagement_id: str, body: LanesIn
) -> Result[RoleListView]:
    with session_scope(sessions) as session:
        if not engagements_repo.exists(session, engagement_id):
            return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)
        repo.set_lanes_from_list(session, engagement_id, body.lanes_from_list)
        audit.record(session, actor=actor_name(config), action="Set lanes from the role list",
                     target_type="engagement", target_id=engagement_id,
                     engagement_id=engagement_id,
                     after={"lanes_from_list": body.lanes_from_list})  # fmt: skip
        return Ok(_view(session, engagement_id))


def map_phrase(
    config: AppConfig, sessions: Sessions, phrase_id: str, body: PhraseChoice
) -> Result[RoleListView]:
    """Map a phrase to a lane once (kept as the lane's other name; the current draft's waiting
    steps placed in it), or dismiss it."""
    with session_scope(sessions) as session:
        found = repo.phrase(session, phrase_id)
        if found is None:
            return Err(ErrorKind.NOT_FOUND, PHRASE_MISSING)
        engagement_id = found.engagement_id
        if body.role_id is None:
            if not body.dismiss:
                return _invalid("role_id", CHOOSE_LANE)
            repo.set_status(session, phrase_id, repo.DISMISSED, None)
            audit.record(session, actor=actor_name(config), action="Dismissed a role phrase",
                         target_type="role_phrase", target_id=phrase_id,
                         engagement_id=engagement_id, after={"phrase": found.phrase})  # fmt: skip
            return Ok(_view(session, engagement_id))
        role = engagements_repo.get_role(session, body.role_id)
        if role is None or role.engagement_id != engagement_id:
            return Err(ErrorKind.NOT_FOUND, ROLE_MISSING)
        names = {grounding.normalise_text(n) for n in (role.name, *role.aliases)}
        if grounding.normalise_text(found.phrase) not in names:
            engagements_repo.update_role(
                session, role.id, {"aliases": [*role.aliases, found.phrase[:TITLE_LIMIT]]}
            )
        repo.set_status(session, phrase_id, repo.MAPPED, role.id)
        placed = 0
        draft = versions_repo.current_draft(session, engagement_id)
        if draft is not None and found.version_id == draft.id:
            waiting = set(found.step_keys)
            for element in map_repo.elements(session, draft.id):
                if element.stable_key in waiting and element.lane_role_id is None:
                    map_repo.update_element(session, element.id, {"lane_role_id": role.id})
                    placed += 1
        audit.record(session, actor=actor_name(config), action="Mapped a role phrase",
                     target_type="role_phrase", target_id=phrase_id, engagement_id=engagement_id,
                     after={"phrase": found.phrase, "role": role.name,
                            "placed": placed})  # fmt: skip
        return Ok(_view(session, engagement_id, placed))


# --- Org Modeling role families --------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Family:
    ref: str
    name: str
    headcount: int
    titles: tuple[str, ...]
    anchor_refs: tuple[str, ...] = ()


ANCHOR_REF = re.compile(r"^RL-\d{1,4}$")


def _taken(
    titles: list[str], roles: list[Any], own: str | None
) -> tuple[list[str], list[TakenTitle]]:
    """(the titles a lane may take, those that already name another lane). A title that is
    another lane's name or other name stays with that lane, so one phrase never names two lanes
    (cross-app scan, DECISIONS 130 and 131)."""
    names = {
        grounding.normalise_text(n): r.name
        for r in roles if r.id != own for n in (r.name, *r.aliases)
    }  # fmt: skip
    kept: list[str] = []
    taken: list[TakenTitle] = []
    for t in titles:
        other = names.get(grounding.normalise_text(t))
        if other is None:
            kept.append(t)
        else:
            taken.append(TakenTitle(title=t, lane=other))
    return kept, taken


def _families(file: dict[str, Any]) -> Result[tuple[str, list[Family]]]:
    """(the unit, its role families) from an Org Modeling return file; nothing else is read."""
    if (
        file.get("format") != "compass-return"
        or not str(file.get("format_version", "")).startswith("1.")
        or file.get("source_app") != "org-modeling"
        or not isinstance(file.get("findings"), list)
    ):
        return _invalid("file", NOT_ORG_MODELING)
    found: dict[str, Family] = {}
    for item in file["findings"]:
        if not isinstance(item, dict) or item.get("kind") != "role_family":
            continue
        ref, name = str(item.get("ref", "")).strip(), " ".join(str(item.get("title", "")).split())
        if not FAMILY_REF.match(ref) or not name or ref in found:
            continue
        metrics = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
        count = metrics.get("headcount") if isinstance(metrics, dict) else 0
        listed = item.get("titles")
        titles: list[Any] = listed if isinstance(listed, list) else []
        clean = tuple(dict.fromkeys(
            t for t in (" ".join(str(x).split()) for x in titles) if t and len(t) <= TITLE_LIMIT
        ))  # fmt: skip
        anchors = item.get("anchor_refs")
        refs = tuple(dict.fromkeys(
            r for r in (str(x).strip() for x in (anchors if isinstance(anchors, list) else []))
            if ANCHOR_REF.match(r)
        ))  # fmt: skip
        found[ref] = Family(ref, name[:80], count if isinstance(count, int) else 0, clean, refs)
    if not found:
        return _invalid("file", NO_FAMILIES)
    return Ok((str(file.get("country", "")), list(found.values())))


def _lane_for(family: Family, roles: list[Any]) -> FamilyLane | None:
    """The lane a family would update: linked to its code first, then one with its name and no
    other code."""
    for role in roles:
        if role.family_ref == family.ref:
            return FamilyLane(role_id=role.id, name=role.name, how="family")
    key = grounding.normalise_text(family.name)
    for role in roles:
        names = {grounding.normalise_text(n) for n in (role.name, *role.aliases)}
        if key in names and not role.family_ref:
            return FamilyLane(role_id=role.id, name=role.name, how="name")
    return None


def _hidden(session: Session, engagement_id: str) -> list[str]:
    return [t.term for t in redaction.name_replacements(session, engagement_id)]


def preview_families(
    sessions: Sessions, engagement_id: str, body: FamiliesIn
) -> Result[FamiliesPreview]:
    match _families(body.file):
        case Err() as err:
            return err
        case Ok(value=(country, families)):
            pass
    with session_scope(sessions) as session:
        if not engagements_repo.exists(session, engagement_id):
            return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)
        roles = engagements_repo.list_roles(session, engagement_id)
        hidden = _hidden(session, engagement_id)
        return Ok(
            FamiliesPreview(
                country=country,
                families=[
                    FamilyPreview(
                        ref=f.ref, name=f.name, headcount=f.headcount,
                        titles=(shown := [t for t in f.titles
                                          if not grounding.scan_redaction_terms(t, hidden)]),
                        lane=(lane := _lane_for(f, roles)),
                        taken=_taken(shown, roles, lane.role_id if lane else None)[1],
                    )
                    for f in families
                ],
            )
        )  # fmt: skip


def import_families(
    config: AppConfig, sessions: Sessions, engagement_id: str, body: FamiliesIn
) -> Result[FamiliesApplied]:
    """The chosen families as lanes: the lane linked or named after each gets its code and job
    titles as other names; otherwise a lane is added. Lanes from the list only is turned on."""
    match _families(body.file):
        case Err() as err:
            return err
        case Ok(value=(_, families)):
            pass
    chosen = list(dict.fromkeys(body.refs))
    if not chosen:
        return _invalid("refs", CHOOSE_FAMILY)
    by_ref = {f.ref: f for f in families}
    missing = next((r for r in chosen if r not in by_ref), None)
    if missing is not None:
        return _invalid("refs", f"{missing} isn't in the file.")
    with session_scope(sessions) as session:
        if not engagements_repo.exists(session, engagement_id):
            return Err(ErrorKind.NOT_FOUND, ENGAGEMENT_MISSING)
        hidden = _hidden(session, engagement_id)
        engagement = engagements_repo.get(session, engagement_id)
        link = engagement.compass if engagement else None
        offered = {r.ref for r in link.roles} if link else set()
        added = linked = anchored = 0
        taken: list[TakenTitle] = []
        for ref in chosen:
            family = by_ref[ref]
            if grounding.scan_redaction_terms(family.name, hidden):
                return _invalid("refs", NAME_THE_WORK)
            titles = [t for t in family.titles if not grounding.scan_redaction_terms(t, hidden)]
            roles = engagements_repo.list_roles(session, engagement_id)
            lane = _lane_for(family, roles)
            titles, apart = _taken(titles, roles, lane.role_id if lane else None)
            taken += apart
            # The Compass anchor role Org Modeling matched the family's titles to, when there is
            # exactly one and the hand-off offers it; a lane's own choice is kept.
            anchor = family.anchor_refs[0] if len(family.anchor_refs) == 1 else None
            anchor = anchor if anchor in offered else None
            if lane is None:
                if engagements_repo.role_name_taken(session, engagement_id, family.name):
                    return _invalid(
                        "refs",
                        f"There is already a lane called {family.name} with another role family.",
                    )
                made = engagements_repo.create_role(
                    session, engagement_id, family.name, titles, False, family_ref=ref
                )
                if anchor:
                    engagements_repo.update_role(session, made.id, {"compass_role_ref": anchor})
                    anchored += 1
                added += 1
                continue
            role = next(r for r in roles if r.id == lane.role_id)
            names = {grounding.normalise_text(n) for n in (role.name, *role.aliases)}
            extra = [t for t in titles if grounding.normalise_text(t) not in names]
            fields: dict[str, Any] = {"family_ref": ref, "aliases": [*role.aliases, *extra]}
            if anchor and not role.compass_role_ref:
                fields["compass_role_ref"] = anchor
                anchored += 1
            engagements_repo.update_role(session, role.id, fields)
            linked += 1
        repo.set_lanes_from_list(session, engagement_id, True)
        audit.record(session, actor=actor_name(config), action="Imported role families",
                     target_type="engagement", target_id=engagement_id,
                     engagement_id=engagement_id,
                     after={"refs": chosen, "added": added, "linked": linked,
                            "anchored": anchored,
                            "taken": [t.model_dump() for t in taken]})  # fmt: skip
        return Ok(
            FamiliesApplied(
                roles=engagements_repo.list_roles(session, engagement_id),
                added=added,
                linked=linked,
                taken=sorted(taken, key=lambda t: (t.lane, t.title)),
                anchored=anchored,
            )
        )
