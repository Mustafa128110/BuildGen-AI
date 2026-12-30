
import json
import unittest
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from buildgen_api.floor_plan_validation import evaluate, report
from buildgen_api.plan_geometry import PlanGeometry
from buildgen_api.revision_routes import validation_issues
from buildgen_api.validation_contracts import DraftSubject


ROOT = Path(__file__).resolve().parents[3]
A = json.loads((ROOT / "frontend/src/features/plan-revisions/data/two-room-plan.json").read_text())
V1 = json.loads((ROOT / "tests/validation/fixtures/v1.json").read_text())


def findings(raw=A, brief=V1, mapping=None):
    return {(item.checkId, item.subjectKey): item for item in evaluate(PlanGeometry.model_validate(raw), brief, mapping)[2]}


def move(raw, room, dx, dy=0):
    raw["rooms"][room]["polygon"] = [[x + dx, y + dy] for x, y in raw["rooms"][room]["polygon"]]


def rectangle(x, y, w, d):
    return [[x, y], [x+w, y], [x+w, y+d], [x, y+d]]


class FloorPlanValidationTest(unittest.TestCase):
    def test_at01_all_applicable_checks_pass_and_evidence_is_exact(self):
        checks = findings()
        self.assertTrue(all(item.outcome == "pass" for item in checks.values() if item.applicability == "applicable"))
        door = checks["BRIEF.DIRECT_DOOR", "kitchen-main:living-main"]
        self.assertEqual(door.evidenceIds, ["room-kitchen", "room-living", "wall-partition", "door-kitchen"])
        self.assertEqual(door.strength, "mandatory")
        self.assertEqual(door.briefRoomIds, ["kitchen-main", "living-main"])

    def test_imported_room_geometry_distinguishes_ring_validity_from_rectilinearity(self):
        raw = deepcopy(A)
        room = raw["rooms"][0]
        room.pop("polygon")
        room["geometry"] = {"type": "Polygon",
                            "coordinates": [[[500.5, 500], [500.5, 6500], [5000, 6500], [5000, 500], [500.5, 500]]]}

        checks = findings(raw)
        self.assertEqual(checks["GEO.RECTILINEAR", "geometry"].outcome, "pass")
        self.assertIn("millimetres", checks["GEO.SCHEMA", "geometry"].message)
        self.assertNotIn("integer", checks["GEO.SCHEMA", "geometry"].message)
        self.assertIn("footprint", checks["GEO.RING", room["id"]].message)
        self.assertNotIn("counterclockwise", checks["GEO.RING", room["id"]].message)

        room["geometry"]["coordinates"][0].pop(-2)
        checks = findings(raw)
        self.assertEqual(checks["GEO.SCHEMA", "geometry"].outcome, "pass")
        self.assertEqual(checks["GEO.RING", room["id"]].outcome, "pass")
        check = checks["GEO.RECTILINEAR", "geometry"]
        self.assertEqual((check.outcome, check.elementIds), ("fail", [room["id"]]))
        self.assertIn(room["id"], check.message)

    def test_rectilinearity_checks_holes_multipolygon_parts_and_optional_boundaries(self):
        raw = deepcopy(A)
        room = raw["rooms"][0]
        room.pop("polygon")
        square = [[500, 500], [3500, 500], [3500, 3500], [500, 3500], [500, 500]]
        hole = [[1000, 1000], [2000, 2500], [2500, 1000], [1000, 1000]]
        island = [[500, 4000], [3500, 4000], [3500, 5000], [500, 4000]]
        angled = {"type": "Polygon", "coordinates": [island]}
        for parts in ([[square, hole]], [[square], [island]]):
            with self.subTest(parts=parts):
                room["geometry"] = {"type": "MultiPolygon", "coordinates": parts}
                check = findings(raw)["GEO.RECTILINEAR", "geometry"]
                self.assertEqual((check.outcome, check.elementIds), ("fail", [room["id"]]))

        room["geometry"] = {"type": "Polygon", "coordinates": [square]}
        raw["entrances"] = [{"id": "entry-zone", "type": "front_door", "geometry": angled}]
        raw["interiorBoundary"] = angled
        check = findings(raw)["GEO.RECTILINEAR", "geometry"]
        self.assertEqual((check.outcome, check.elementIds), ("fail", ["entry-zone"]))
        self.assertIn("interior boundary", check.message)

    def test_at02_structure_has_readable_paths_and_check_ids(self):
        ring = A["rooms"][0]["polygon"]
        cases = [
            ("GEO.RING", "geometry.rooms.0.polygon", "positive area",
             lambda a: a["rooms"][0].update(polygon=[[0,0],[4000,0],[4000,4000],[1000,4000],[1000,-1000],[0,-1000]])),
            ("GEO.RING", "geometry.rooms.0.polygon", "closing vertex",
             lambda a: a["rooms"][0].update(polygon=ring + ring[:1])),
            ("GEO.RING", "geometry.rooms.0.polygon", "distinct",
             lambda a: a["rooms"][0].update(polygon=ring[:2] + ring[1:])),
            ("GEO.RING", "geometry.rooms.0.polygon", "counterclockwise",
             lambda a: a["rooms"][0].update(polygon=list(reversed(ring)))),
            ("GEO.RECTILINEAR", "geometry.rooms.0.polygon", "horizontal or vertical",
             lambda a: a["rooms"][0]["polygon"][0].__setitem__(0, 501)),
            ("GEO.SCHEMA", "geometry.rooms.0.polygon.0.0", "integer",
             lambda a: a["rooms"][0]["polygon"][0].__setitem__(0, 500.5)),
            ("GEO.SCHEMA", "geometry", "room-living", lambda a: a["rooms"][1].update(id="room-living")),
            ("GEO.OPENING_HOST", "geometry", "door-kitchen", lambda a: a["openings"][0].update(wallId="orphan")),
            ("GEO.OPENING_HOST", "geometry", "door-kitchen", lambda a: a["openings"][0].update(widthMm=6000)),
            ("GEO.SCHEMA", "geometry.schemaVersion", "less than or equal", lambda a: a.update(schemaVersion=2)),
        ]
        for check, path, message, mutate in cases:
            with self.subTest(check=check, message=message):
                raw = deepcopy(A)
                mutate(raw)
                with self.assertRaises(ValidationError) as caught:
                    PlanGeometry.model_validate(raw)
                issue = validation_issues(caught.exception, stored_geometry=True)[0]
                self.assertEqual((issue["checkId"], issue["path"], issue["outcome"]), (check, path, "fail"))
                self.assertIn(message, issue["message"])

    def test_at03_exact_contacts_overlap_and_concave_containment(self):
        pair = ("GEO.ROOM_OVERLAP", "room-kitchen:room-living")
        living = ("GEO.PLOT_CONTAINMENT", "room-living")
        self.assertEqual(findings()[pair].measuredValue, 0)
        raw = deepcopy(A)
        move(raw, 1, 0, 6000)
        self.assertEqual(findings(raw)[pair].outcome, "pass")
        move(raw, 0, -500)
        self.assertEqual(findings(raw)[living].outcome, "pass")
        move(raw, 0, -1)
        self.assertEqual(findings(raw)[living].outcome, "fail")
        raw = deepcopy(A)
        move(raw, 1, -1)
        self.assertEqual(findings(raw)[pair].measuredValue, 6000)
        raw["rooms"][1]["polygon"] = rectangle(1000, 1000, 100, 100)
        self.assertEqual(findings(raw)[pair].measuredValue, 10000)
        raw["plot"] = [[0,0],[10000,0],[10000,8000],[3500,8000],[3500,3000],[2500,3000],[2500,8000],[0,8000]]
        self.assertEqual(findings(raw)[living].outcome, "fail")
        self.assertEqual(findings(raw)["BRIEF.PLOT_DIMENSIONS", "plot"].outcome, "pass")
        raw["plot"] = rectangle(0, 0, 9999, 8000)
        self.assertEqual(findings(raw)["BRIEF.PLOT_DIMENSIONS", "plot"].outcome, "fail")

    def test_at04_missing_rooms_and_empty_geometry(self):
        for count in (0, 1):
            with self.subTest(count=count):
                checks = findings(A | {"rooms": A["rooms"][:count], "walls": [], "openings": []})
                self.assertEqual(checks["BRIEF.ROOM_COUNT", "kitchen"].outcome, "fail")
                self.assertEqual(checks["BRIEF.ROOM_COUNT", "living"].outcome, "pass" if count else "fail")
                self.assertEqual(checks["BRIEF.ROOM_INSTANCE", "kitchen-main"].elementIds, [])
                self.assertEqual(checks["BRIEF.WIDTH", "kitchen-main"].outcome, "unknown")
                self.assertEqual(checks["BRIEF.DIRECT_DOOR", "kitchen-main:living-main"].outcome, "unknown")
                self.assertEqual(checks["GEO.ROOM_CONNECTIVITY", "required-rooms"].outcome, "unknown")

    def test_at05_inclusive_limits_and_l_shape(self):
        for index, field, bound, check, value in [
            (1, "minWidthMm", 3501, "WIDTH", 3500), (0, "maxDepthMm", 5999, "DEPTH", 6000),
            (0, "minAreaMm2", 27000001, "AREA", 27000000), (0, "maxAreaMm2", 26999999, "AREA", 27000000),
        ]:
            brief = deepcopy(V1)
            room = brief["rooms"][index]
            opposing = ("min" if field.startswith("max") else "max") + field[3:]
            room.pop(opposing, None)
            room[field] = bound
            item = findings(brief=brief)[f"BRIEF.{check}", room["id"]]
            self.assertEqual((item.outcome, item.measuredValue), ("fail", value))
            self.assertIn(bound, item.threshold.values())
        raw = deepcopy(A)
        raw["rooms"][0]["polygon"] = [[0,0],[4000,0],[4000,2000],[2000,2000],[2000,4000],[0,4000]]
        checks = findings(raw)
        self.assertEqual([checks[f"BRIEF.{measure}", "living-main"].measuredValue for measure in ("WIDTH","DEPTH","AREA")],
                         [4000, 4000, 12000000])

    def test_at06_relationships_evidence_and_indirect_connectivity(self):
        door = ("BRIEF.DIRECT_DOOR", "kitchen-main:living-main")
        graph = ("GEO.ROOM_CONNECTIVITY", "required-rooms")
        no_model = A | {"walls": [], "openings": []}
        self.assertEqual(findings(no_model)[door].outcome, "unknown")
        raw = deepcopy(A)
        raw["openings"][0]["kind"] = "window"
        self.assertEqual(findings(raw)[door].outcome, "unknown")
        raw = deepcopy(A)
        raw["walls"][0]["start"][1] = 0
        raw["openings"][0]["offsetMm"] = 400
        self.assertEqual(findings(raw)[door].outcome, "unknown")
        raw = deepcopy(A)
        wall = raw["walls"][0]
        wall["end"], wall["start"] = wall["start"], wall["end"]
        raw["openings"][0]["offsetMm"] = 6000 - 1050 - 900
        self.assertEqual(findings(raw)[door].evidenceIds, findings()[door].evidenceIds)
        move(raw, 1, 1)
        self.assertEqual((findings(raw)[door].outcome, findings(raw)[graph].outcome), ("fail", "fail"))
        move(raw, 1, -2)
        self.assertEqual((findings(raw)[door].outcome, findings(raw)[graph].outcome), ("unknown", "unknown"))
        raw = deepcopy(A)
        raw["rooms"][1]["type"] = "bath"
        raw["rooms"].append({"id": "zone-end", "type": "kitchen", "polygon": rectangle(8500, 500, 1000, 6000)})
        raw["walls"].append(raw["walls"][0] | {"id": "second-wall", "start": [8500,500], "end": [8500,6500]})
        raw["openings"].append(raw["openings"][0] | {"id": "second-door", "wallId": "second-wall"})
        checks = findings(raw)
        self.assertEqual((checks[door].outcome, checks[graph].outcome), ("fail", "pass"))

    def test_at07_named_mapping_strength_and_ambiguity(self):
        raw = deepcopy(A)
        raw["rooms"][1]["type"] = "bedroom"
        raw["rooms"].append({"id": "zone-other", "type": "bedroom", "polygon": rectangle(8500, 500, 1000, 6000)})
        brief = deepcopy(V1)
        brief["rooms"][1] = {"id": "bed-a", "type": "bedroom", "minWidthMm": 3000}
        brief["rooms"].append({"id": "bed-b", "type": "bedroom"})
        brief["relationships"] = [
            {"roomA": "living-main", "roomB": "bed-a", "kind": "direct_door", "strength": "mandatory"},
            {"roomA": "living-main", "roomB": "bed-b", "kind": "shared_wall", "strength": "preferred"},
        ]
        expected = [("room-kitchen", "zone-other", "pass", "fail"), ("zone-other", "room-kitchen", "fail", "pass")]
        for first, second, mandatory, preferred in expected:
            checks = findings(raw, brief, {"living-main": "room-living", "bed-a": first, "bed-b": second})
            for kind, ref, outcome, strength in [("DIRECT_DOOR", "bed-a", mandatory, "mandatory"),
                                                  ("SHARED_WALL", "bed-b", preferred, "preferred")]:
                item = checks[f"BRIEF.{kind}", f"{ref}:living-main"]
                self.assertEqual((item.outcome, item.strength), (outcome, strength))
        checks = findings(raw, brief)
        self.assertEqual(checks["BRIEF.ROOM_COUNT", "bedroom"].outcome, "pass")
        self.assertEqual(checks["BRIEF.ROOM_INSTANCE", "bed-a"].outcome, "unknown")
        self.assertEqual(checks["BRIEF.WIDTH", "bed-a"].outcome, "unknown")
        duplicate = findings(raw, brief, {"living-main": "zone-other", "bed-a": "room-kitchen", "bed-b": "room-kitchen"})
        self.assertTrue(all(duplicate["BRIEF.ROOM_INSTANCE", ref].outcome == "fail"
                            for ref in ("living-main", "bed-a", "bed-b")))

    def test_fingerprint_is_canonical_and_totals_exclude_unspecified(self):
        ids = [uuid4() for _ in range(3)]
        subject = DraftSubject(draftToken=uuid4())
        first = report(PlanGeometry.model_validate(A), V1, subject, *ids)
        reordered = dict(reversed(list(A.items())))
        self.assertEqual(report(PlanGeometry.model_validate(reordered), V1, subject, *ids), first)
        self.assertEqual(sum(first.totals.values()), sum(item.applicability == "applicable" for item in first.findings))
        raw = deepcopy(A)
        move(raw, 1, -1)
        self.assertNotEqual(report(PlanGeometry.model_validate(raw), V1, subject, *ids).geometryFingerprint,
                            first.geometryFingerprint)
