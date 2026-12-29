import json
import unittest
from pathlib import Path

from buildgen_api.brief_contracts import StructuredBrief
from buildgen_api.generation_catalogue import retrieve
from buildgen_api.generation_geometry import UnusableOutput, source_checks
from buildgen_api.plan_geometry import PlanGeometry
from buildgen_api.resplan_layout import adapt_resplan, model_request
from buildgen_api.validation_geometry import room_limits


ROOT = Path(__file__).resolve().parents[2]
BRIEF = json.loads((ROOT / "requirements/fixtures/canonical.json").read_text(encoding="utf-8"))


def modeled_zone(item, kind, coordinates):
    return {"id": item["id"], "type": item["type"], "geometry": {"type": kind, "coordinates": coordinates}}


def ring(x, y, w, h):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]]


def sample_layout(request):
    empty = {"type": "MultiPolygon", "coordinates": []}
    return {
        "schema_version": request["schema_version"], "units": "mm", "coordinate_system": "plan_local",
        "interior_boundary": request["building_envelope"],
        "rooms": [
            modeled_zone(request["rooms"][0], "MultiPolygon",
                         [[ring(0.5, 500, 2000, 1000), ring(1000, 700, 200, 500)], [ring(0.5, 2000, 1000, 1000)]]),
            modeled_zone(request["rooms"][1], "Polygon", [ring(3000, 0, 2000, 3000)]),
            modeled_zone(request["rooms"][2], "Polygon", [ring(6000, 0, 2000, 2000)]),
        ],
        "entrances": [modeled_zone(entrance, "Polygon", [ring(0, 0, 900, 150)]) for entrance in request["entrances"]],
        "walls": empty, "doors": empty, "windows": empty, "additional_spaces": {}, "connections": [],
    }


class ResPlanTests(unittest.TestCase):
    def setUp(self):
        self.brief = StructuredBrief.model_validate(BRIEF | {"entranceRoomId": "bedroom-east"})
        self.request = model_request(self.brief)

    def test_brief_projects_exact_renderer_contract(self):
        self.assertEqual(set(self.request), {"schema_version", "units", "storeys",
                                             "building_envelope", "rooms", "entrances", "connections"})
        self.assertEqual(self.request["building_envelope"]["coordinates"][0][2], (10001, 8000))
        self.assertEqual([room["type"] for room in self.request["rooms"]], ["bedroom", "bedroom", "bathroom"])
        self.assertEqual(self.request["rooms"][0]["measurements"]["bounding_width_mm"], 3000)
        self.assertGreaterEqual(self.request["rooms"][0]["measurements"]["area_mm2"], 12345678)
        self.assertLessEqual(self.request["rooms"][1]["measurements"]["area_mm2"], 15000000)
        self.assertEqual([link["type"] for link in self.request["connections"]], ["via_door", "adjacency", "direct"])
        self.assertEqual(self.request["connections"][-1]["to"], "bedroom-east")
        self.assertIsNone(retrieve(self.brief))

    def test_polygon_candidate_roundtrips_holes_parts_and_entrance(self):
        raw = sample_layout(self.request)
        geometry, mapping = adapt_resplan(json.dumps(raw), self.brief)
        saved = geometry.model_dump(mode="json")
        self.assertEqual(saved["rooms"][0]["geometry"], raw["rooms"][0]["geometry"])
        self.assertEqual(saved["entrances"], raw["entrances"])
        self.assertEqual(saved["rooms"][2]["type"], "bath")
        self.assertEqual(PlanGeometry.model_validate(saved), geometry)
        measurements = {name: value for name, _, value, _, _ in room_limits(self.brief.rooms[0], geometry.rooms[0])}
        self.assertEqual(measurements, {"WIDTH": 2000, "DEPTH": 2500, "AREA": 2900000})
        self.assertEqual(source_checks(geometry, self.brief, mapping)["structural"], "pass")

    def test_wrong_model_metadata_or_geometry_is_rejected(self):
        original = sample_layout(self.request)
        for change in ({"units": "source_units"}, {"coordinate_system": "normalized"}, {"rooms": []},
                       {"entrances": []}, {"rooms": [original["rooms"][0]] * 3}):
            with self.subTest(change=change), self.assertRaises(UnusableOutput):
                adapt_resplan(json.dumps(original | change), self.brief)
        original["rooms"][1]["geometry"]["coordinates"][0].pop()
        with self.assertRaises(UnusableOutput):
            adapt_resplan(json.dumps(original), self.brief)

    def test_repaired_envelope_keeps_polygonal_area(self):
        raw = sample_layout(self.request)
        interior = {"type": "Polygon", "coordinates": [ring(0, 0, 9000, 7500)]}
        raw["interior_boundary"] = {
            "type": "GeometryCollection",
            "geometries": [interior, {"type": "LineString", "coordinates": [[9000, 0], [9200, 0]]}],
        }
        geometry, _ = adapt_resplan(json.dumps(raw), self.brief)
        self.assertEqual(geometry.model_dump(mode="json")["interiorBoundary"], interior)
