
from collections import Counter, defaultdict
from hashlib import sha256
import json

from .brief_contracts import GenerationBriefError, require_generation_brief
from .plan_geometry import PlanGeometry, PolygonZone
from .revision_contracts import LegacyBrief
from .validation_contracts import Finding, ValidationReport
from .validation_geometry import GeometryEvidence, bounds, footprint_has_diagonal_edges, room_limits, within_bounds


def finding(check, key, outcome, reason, message, **facts):
    return Finding(checkId=check, subjectKey=key, outcome=outcome, reasonCode=reason, message=message, **facts)


def result(check, key, passed, good, bad, **facts):
    reason, message = good if passed else bad
    return finding(check, key, "pass" if passed else "fail", reason, message, **facts)


def skip(check, key, message, applicability="inapplicable", **facts):
    return finding(check, key, "unknown", applicability, message, applicability=applicability, **facts)


def design_geometry(evidence):
    for room_id, inside in evidence.covered.items():
        yield result("GEO.PLOT_CONTAINMENT", room_id, inside,
                     ("covered", f"{room_id} lies inside or on the plot boundary."),
                     ("room_outside_plot", f"{room_id} extends beyond the plot."), elementIds=[room_id])
    for (left, right), pair in evidence.pairs.items():
        yield result("GEO.ROOM_OVERLAP", f"{left}:{right}", pair.overlap == 0,
                     ("disjoint_interiors", f"{left} and {right} have disjoint interiors."),
                     ("room_overlap", f"{left} overlaps {right} by {pair.overlap:,} mm²."),
                     elementIds=[left, right], measuredValue=pair.overlap, unit="mm²", threshold={"max": 0})


def counts(geometry, required):
    actual = Counter(room.type for room in geometry.rooms)
    for kind, minimum in Counter(required).items():
        observed = actual[kind]
        yield result("BRIEF.ROOM_COUNT", kind, observed >= minimum,
                     ("minimum_met", f"{observed} {kind} room(s) meet the required minimum of {minimum}."),
                     ("missing_required_room", f"Add {minimum - observed} required room(s) of type {kind}."),
                     roomType=kind, measuredValue=observed, unit="rooms", threshold={"min": minimum},
                     elementIds=sorted(room.id for room in geometry.rooms if room.type == kind))


def instances(requirements, rooms, mapping):
    requested = Counter(req.type for req in requirements)
    by_type = defaultdict(list)
    for room in rooms.values():
        by_type[room.type].append(room)
    used = Counter(value for value in (mapping or {}).values() if isinstance(value, str))
    for req in requirements:
        facts = {"briefRoomIds": [req.id], "roomType": req.type}
        options = by_type[req.type]
        if mapping is not None:
            mapped = mapping.get(req.id)
            zone = rooms.get(mapped) if isinstance(mapped, str) else None
            if zone and zone.type == req.type and used[mapped] == 1:
                yield req, zone, finding("BRIEF.ROOM_INSTANCE", req.id, "pass", "source_binding",
                                         f"{req.id} is mapped to {zone.id}.", elementIds=[zone.id], **facts)
            else:
                yield req, None, finding("BRIEF.ROOM_INSTANCE", req.id, "fail", "missing_room_instance",
                                         f"{req.id} ({req.type}) has no valid one-to-one source binding.",
                                         elementIds=[zone.id] if zone else [], **facts)
        elif requested[req.type] == 1 and len(options) <= 1:
            zone = options[0] if options else None
            yield req, zone, result("BRIEF.ROOM_INSTANCE", req.id, zone is not None,
                                    ("unique_type_binding", f"{req.id} is identified by its unique {req.type} zone."),
                                    ("missing_room_instance", f"Add room instance {req.id} ({req.type})."),
                                    elementIds=[zone.id] if zone else [], **facts)
        else:
            yield req, None, finding("BRIEF.ROOM_INSTANCE", req.id, "unknown", "ambiguous_assignment",
                                     f"A unique zone cannot be assigned to {req.id} ({req.type}).",
                                     elementIds=[zone.id for zone in options], **facts)


def limits(req, room):
    for measure, unit, value, minimum, maximum in room_limits(req, room):
        check = f"BRIEF.{measure}"
        threshold = {key: bound for key, bound in (("min", minimum), ("max", maximum)) if bound is not None}
        facts = {"briefRoomIds": [req.id], "elementIds": [room.id] if room else [],
                 "unit": unit, "threshold": threshold or None}
        label = f"{req.id} {measure.lower()}"
        if not threshold:
            yield skip(check, req.id, f"The brief specifies no {measure.lower()} bound for {req.id}.", "unspecified", **facts)
        elif value is None:
            yield finding(check, req.id, "unknown", "unresolved_instance", f"{label} needs a resolved room.", **facts)
        else:
            measured = f"{label} measures {value:,} {unit}"
            yield result(check, req.id, within_bounds(value, minimum, maximum),
                         ("within_bounds", f"{measured} and meets the specified bounds."),
                         ("outside_bounds", f"{measured} and is outside the specified bounds."),
                         measuredValue=value, **facts)


def relationship(rule, resolved, evidence):
    brief_pair = [rule.roomA, rule.roomB]
    key = ":".join(brief_pair)
    check = f"BRIEF.{rule.kind.upper()}"
    zones = sorted(resolved[ref].id for ref in brief_pair if ref in resolved)
    facts = {"briefRoomIds": brief_pair, "elementIds": zones, "strength": rule.strength}
    label = f"{rule.roomA} and {rule.roomB}"
    relation = rule.kind.replace("_", " ")
    if len(zones) < 2:
        return finding(check, key, "unknown", "unresolved_instance", f"{label} need resolved zones to check {relation}.", **facts)
    pair = evidence.pairs[tuple(zones)]
    if pair.overlap:
        return finding(check, key, "unknown", "overlapping_zones", f"{label} overlap, so {relation} is inconclusive.", **facts)
    if not pair.shared:
        return finding(check, key, "fail", "no_shared_boundary", f"{label} have no positive-length shared boundary.", **facts)
    if ids := pair.evidence.get(rule.kind):
        return finding(check, key, "pass", "modeled_relationship", f"{label} have a modeled {relation}.",
                       evidenceIds=ids, **facts)
    return finding(check, key, "unknown", "missing_modeled_evidence",
                   f"{label} share a boundary. Modeled {relation} evidence is missing or inconclusive.", **facts)


def connects(required, edges):
    neighbors = defaultdict(set)
    for left, right in edges:
        neighbors[left].add(right)
        neighbors[right].add(left)
    visited, queue = set(), [min(required)]
    while queue:
        room = queue.pop()
        if room not in visited:
            visited.add(room)
            queue.extend(neighbors[room] - visited)
    return required <= visited


def connectivity(requirements, resolved, evidence):
    check = "GEO.ROOM_CONNECTIVITY"
    required = {room.id for room in resolved.values()}
    facts = {"briefRoomIds": [req.id for req in requirements], "elementIds": sorted(required)}
    if len(requirements) < 2:
        return skip(check, "required-rooms", "Connectivity requires at least two requested rooms.", **facts)
    if len(required) != len(requirements):
        return finding(check, "required-rooms", "unknown", "unresolved_instance",
                       "Connectivity needs a resolved zone for every required room.", **facts)
    if any(item.overlap and required.issuperset(pair) for pair, item in evidence.pairs.items()):
        return finding(check, "required-rooms", "unknown", "overlapping_zones",
                       "Required rooms overlap, making their connectivity inconclusive.", **facts)
    observed = {pair: item.evidence["direct_door"] for pair, item in evidence.pairs.items()
                if "direct_door" in item.evidence}
    if connects(required, observed):
        return finding(check, "required-rooms", "pass", "observed_door_path",
                       "Modeled doors connect all required rooms.", evidenceIds=sorted({id for ids in observed.values() for id in ids}), **facts)
    if connects(required, (pair for pair, item in evidence.pairs.items() if item.shared)):
        return finding(check, "required-rooms", "unknown", "missing_modeled_evidence",
                       "Shared boundaries could connect the required rooms. Door evidence is incomplete.", **facts)
    if connects(required, (pair for pair, item in evidence.pairs.items() if item.shared or item.overlap)):
        return finding(check, "required-rooms", "unknown", "overlapping_zones",
                       "Overlapping zones make required-room connectivity inconclusive.", **facts)
    return finding(check, "required-rooms", "fail", "no_possible_path",
                   "Shared boundaries cannot connect all required rooms.", **facts)


def decoded_brief(payload):
    schema = payload.get("schemaVersion") if isinstance(payload, dict) else None
    schema = schema if type(schema) is int else None
    try:
        return "structured", schema, require_generation_brief(payload)
    except GenerationBriefError as error:
        if error.data["code"] == "legacy_brief":
            return "legacy", None, LegacyBrief.model_validate(payload)
        return error.data["code"].removesuffix("_brief"), schema, None


def brief_findings(geometry, evidence, status, brief, mapping):
    if brief is None:
        yield finding("BRIEF.STATUS", "brief", "unknown", f"{status}_brief",
                      "The linked brief schema is unsupported." if status == "unsupported"
                      else "The linked brief could not be read.")
        for check in ("BRIEF.PLOT_DIMENSIONS", "BRIEF.ROOM_COUNT", "BRIEF.ROOM_INSTANCE", "GEO.ROOM_CONNECTIVITY"):
            yield finding(check, "brief", "unknown", f"{status}_brief", "This check needs a readable linked brief.")
        return
    _, _, width, depth = bounds(geometry.plot)
    value = {"width": width, "depth": depth}
    expected = {"width": brief.plotWidthMm, "depth": brief.plotDepthMm}
    yield result("BRIEF.PLOT_DIMENSIONS", "plot", value == expected,
                 ("extent_match", "Plot extents equal the linked brief dimensions."),
                 ("extent_mismatch", f"Plot extents are {width:,} × {depth:,} mm. The brief specifies "
                  f"{brief.plotWidthMm:,} × {brief.plotDepthMm:,} mm."),
                 measuredValue=value, threshold=expected, unit="mm")
    if status == "legacy":
        yield from counts(geometry, brief.requiredRoomTypes)
        if not brief.requiredRoomTypes:
            yield skip("BRIEF.ROOM_COUNT", "brief", "The legacy brief specifies no required room types.", "unspecified")
        message = "Legacy brief. Open it in Requirements and confirm a structured copy for instance-level checks."
        yield finding("BRIEF.ROOM_INSTANCE", "brief", "unknown", "legacy_brief", message)
        if len(brief.requiredRoomTypes) < 2:
            yield skip("GEO.ROOM_CONNECTIVITY", "required-rooms", "Connectivity requires at least two requested rooms.")
        else:
            yield finding("GEO.ROOM_CONNECTIVITY", "required-rooms", "unknown", "legacy_brief", message)
        return
    yield from counts(geometry, [req.type for req in brief.rooms])
    resolved = {}
    for req, room, binding in instances(brief.rooms, evidence.rooms, mapping):
        yield binding
        if room:
            resolved[req.id] = room
        yield from limits(req, room)
    for rule in brief.relationships:
        yield relationship(rule, resolved, evidence)
    specified = {rule.kind for rule in brief.relationships}
    for kind in ("shared_wall", "direct_door"):
        if kind not in specified:
            yield skip(f"BRIEF.{kind.upper()}", "brief", f"The brief specifies no {kind.replace('_', ' ')} relationships.",
                       "unspecified")
    yield connectivity(brief.rooms, resolved, evidence)


def rectilinearity_finding(geometry: PlanGeometry) -> Finding:
    affected_ids = sorted(
        zone.id for zone in (*geometry.rooms, *geometry.entrances)
        if isinstance(zone, PolygonZone) and footprint_has_diagonal_edges(zone.geometry)
    )
    affected = [f"zone {zone_id}" for zone_id in affected_ids]
    if geometry.interiorBoundary is not None and footprint_has_diagonal_edges(geometry.interiorBoundary):
        affected.append("the interior boundary")
    if affected:
        return finding("GEO.RECTILINEAR", "geometry", "fail", "diagonal_edges",
                       f"Diagonal edges found in {', '.join(affected)}. Rectilinear edges run horizontally or vertically.",
                       elementIds=affected_ids)
    return finding("GEO.RECTILINEAR", "geometry", "pass", "axis_aligned",
                   "All boundary edges and wall centrelines run horizontally or vertically.")


def evaluate(geometry, payload, mapping=None):
    status, schema, brief = decoded_brief(payload)
    evidence = GeometryEvidence(geometry)
    findings = [
        finding("GEO.SCHEMA", "geometry", "pass", "canonical_schema",
                "Geometry matches plan schema 1 and uses local coordinates in millimetres."),
        finding("GEO.RING", "plot", "pass", "valid_ring", "The plot ring is simple and counterclockwise."),
        rectilinearity_finding(geometry),
    ]
    if geometry.openings:
        findings.append(finding("GEO.OPENING_HOST", "openings", "pass", "valid_hosts", "All openings fit their host walls.",
                                elementIds=sorted(opening.id for opening in geometry.openings)))
    else:
        findings.append(skip("GEO.OPENING_HOST", "openings", "The plan contains no openings."))
    for room_id, room in evidence.rooms.items():
        message = (f"{room_id} has a valid footprint with closed rings." if isinstance(room, PolygonZone)
                   else f"{room_id} has a simple counterclockwise ring.")
        findings.append(finding("GEO.RING", room_id, "pass", "valid_ring", message, elementIds=[room_id]))
    findings.extend(design_geometry(evidence))
    if not evidence.rooms:
        findings.append(skip("GEO.PLOT_CONTAINMENT", "rooms", "The plan contains no room zones."))
    if len(evidence.rooms) < 2:
        findings.append(skip("GEO.ROOM_OVERLAP", "rooms", "Overlap requires at least two room zones."))
    findings.extend(brief_findings(geometry, evidence, status, brief, mapping))
    return status, schema, findings


def report(geometry, payload, subject, project_id, plan_id, brief_id, mapping=None):
    status, schema, findings = evaluate(geometry, payload, mapping)
    canonical = json.dumps(geometry.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    totals = Counter(item.outcome for item in findings if item.applicability == "applicable")
    return ValidationReport(projectId=project_id, planId=plan_id, briefVersionId=brief_id,
                            briefSchemaVersion=schema, briefStatus=status, subject=subject,
                            geometryFingerprint=f"sha256:{sha256(canonical.encode()).hexdigest()}",
                            findings=findings, totals={key: totals[key] for key in ("pass", "fail", "unknown")})


def compatibility_warnings(geometry, findings, codes):
    room_order = {room.id: index for index, room in enumerate(geometry.rooms)}
    outside, overlaps, brief = [], [], []
    for item in findings:
        if item.outcome != "fail" or item.reasonCode not in codes:
            continue
        code = item.reasonCode
        ids = sorted(item.elementIds, key=room_order.__getitem__)
        if code == "room_outside_plot":
            outside.append({"code": code, "elementIds": ids, "message": item.message})
        elif code == "room_overlap":
            overlaps.append({"code": code, "elementIds": ids, "message": f"{ids[0]} overlaps {ids[1]}."})
        else:
            message = f"Add room instance {item.subjectKey}." if code == "missing_room_instance" else item.message
            brief.append({"code": code, "elementIds": [], "message": message})
    return [
        *sorted(outside, key=lambda item: room_order[item["elementIds"][0]]),
        *sorted(overlaps, key=lambda item: tuple(room_order[key] for key in item["elementIds"])),
        *brief,
    ]


WARNING_CODES = {"room_outside_plot", "room_overlap", "missing_required_room"}


def draft_warnings(geometry, required_room_types):
    evidence = GeometryEvidence(geometry, relationships=False)
    return compatibility_warnings(geometry, [*design_geometry(evidence), *counts(geometry, required_room_types)], WARNING_CODES)


def revision_warnings(geometry, payload):
    status, _, brief = decoded_brief(payload)
    required = []
    if status == "structured":
        required = [req.type for req in brief.rooms]
    elif status == "legacy":
        required = brief.requiredRoomTypes
    return draft_warnings(geometry, required)
