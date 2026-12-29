import json
from collections import Counter

from pydantic import ValidationError

from .brief_contracts import RoomRequirement, StructuredBrief
from .generation_geometry import rectangle
from .generation_provider import DATA
from .floor_plan_validation import draft_warnings
from .plan_geometry import PlanGeometry, Room
from .validation_geometry import GeometryEvidence, bounds, room_limits, within_bounds


def fits(requirement: RoomRequirement, room):
    return requirement.type == room.type and all(
        within_bounds(value, minimum, maximum)
        for _, _, value, minimum, maximum in room_limits(requirement, room)
    )


def rank_mapping(brief, geometry, evidence):
    options = {req.id: sorted(room.id for room in geometry.rooms if fits(req, room)) for req in brief.rooms}
    order = sorted(options, key=lambda ref: (len(options[ref]), ref))
    best = None

    def evaluate(mapping, rules):
        return [
            {**rule.model_dump(), "elementIds": evidence.get(
                (*sorted((mapping[rule.roomA], mapping[rule.roomB])), rule.kind), [],
            )}
            for rule in rules if rule.roomA in mapping and rule.roomB in mapping
        ]

    mandatory = [rule for rule in brief.relationships if rule.strength == "mandatory"]
    preferred = [rule for rule in brief.relationships if rule.strength == "preferred"]

    def assign(mapping, used):
        nonlocal best
        required = evaluate(mapping, mandatory)
        if any(not rule["elementIds"] for rule in required):
            return
        if len(mapping) == len(order):
            preferences = evaluate(mapping, preferred)
            score = sum(bool(rule["elementIds"]) for rule in preferences)
            if best is None or score > best[0]:
                best = score, mapping, required + preferences
            return
        ref = order[len(mapping)]
        for zone in options[ref]:
            if zone not in used:
                assign({**mapping, ref: zone}, used | {zone})

    assign({}, set())
    return best


def retrieve(brief: StructuredBrief, catalogue=None):
    if brief.entranceRoomId:
        return None
    catalogue = catalogue if catalogue is not None else json.loads(
        (DATA / "catalogue-v1.json").read_text(encoding="utf-8"),
    )
    best = None
    desired = Counter(room.type for room in brief.rooms)
    plot = set(rectangle(0, 0, brief.plotWidthMm, brief.plotDepthMm))
    for entry in sorted(catalogue["entries"], key=lambda item: item["id"]):
        if entry.get("approved") is not True or entry.get("storeys") != 1 or not entry.get("rights") or not entry.get("authorship"):
            continue
        try:
            geometry = PlanGeometry.model_validate(entry["geometry"])
        except (KeyError, ValidationError):
            continue
        # The authored release caps entries at eight zones to bound exact assignment.
        if (len(geometry.rooms) > 8 or len(geometry.plot) != 4 or set(geometry.plot) != plot
                or Counter(room.type for room in geometry.rooms) != desired
                or any(not isinstance(room, Room) or len(room.polygon) != 4
                       or set(room.polygon) != set(rectangle(*bounds(room.polygon))) for room in geometry.rooms)
                or draft_warnings(geometry, [])):
            continue
        ranked = rank_mapping(brief, geometry, GeometryEvidence(geometry).relationship_evidence())
        if ranked is None:
            continue
        score, mapping, rules = ranked
        if best is None or score > best[0]:
            best = score, geometry, mapping, {
                "catalogueRelease": catalogue["release"], "entryId": entry["id"],
                "authorship": entry["authorship"], "rights": entry["rights"],
                "eligibility": {"exactPlot": True, "exactRoomMix": True, "boundsFit": True,
                                "preferredMatches": score, "relationships": rules},
            }
    return best[1:] if best is not None else None
