import json
import unittest
from pathlib import Path

from pydantic import ValidationError

from buildgen_api.floor_plan_validation import draft_warnings
from buildgen_api.plan_geometry import PlanGeometry


FIXTURE = Path(__file__).resolve().parents[3] / "frontend/src/features/plan-revisions/data/two-room-plan.json"


def sample():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class PlanGeometryTests(unittest.TestCase):
    def test_contract_roundtrips_fixture_and_accepts_touching_room_edges(self):
        data = sample()
        geometry = PlanGeometry.model_validate(data)
        self.assertEqual(geometry.model_dump(mode="json"), data)
        self.assertEqual(draft_warnings(geometry, ["living", "kitchen"]), [])

    def test_rejects_invalid_rings(self):
        for ring in [
            [[0, 0], [100, 0], [100, 100], [10, 110]],
            [[0, 0], [0, 100], [100, 100], [100, 0]],
            [[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]],
            [[0, 0], [50, 0], [150, 0], [100, 0]],
            [[0, 0], [5000, 0], [5000, 5000], [1000, 5000], [1000, -1000],
             [3000, -1000], [3000, 4000], [0, 4000]],
        ]:
            with self.subTest(ring=ring), self.assertRaises(ValidationError):
                PlanGeometry.model_validate({**sample(), "plot": ring})

    def test_rejects_coerced_coordinates_and_unknown_schema(self):
        for value in [True, "0", 0.0]:
            data = sample()
            data["plot"][0][0] = value
            with self.subTest(value=value), self.assertRaises(ValidationError):
                PlanGeometry.model_validate(data)
        for version in [True, 2]:
            with self.assertRaises(ValidationError):
                PlanGeometry.model_validate({**sample(), "schemaVersion": version})

    def test_rejects_duplicate_ids_and_invalid_openings(self):
        for replacement in [{"id": "room-living"}, {"wallId": "missing"}, {"offsetMm": 5700}, {"heightMm": 2900}]:
            data = sample()
            data["openings"][0].update(replacement)
            with self.subTest(replacement=replacement), self.assertRaises(ValidationError):
                PlanGeometry.model_validate(data)

    def test_valid_draft_can_have_overlap_containment_and_brief_warnings(self):
        data = sample()
        data["rooms"][1]["polygon"] = [[4800, 500], [10500, 500], [10500, 6500], [4800, 6500]]
        warnings = draft_warnings(PlanGeometry.model_validate(data), ["kitchen", "kitchen"])
        self.assertEqual([item["code"] for item in warnings], ["room_outside_plot", "room_overlap", "missing_required_room"])
        self.assertEqual(warnings[1]["elementIds"], ["room-living", "room-kitchen"])
        self.assertEqual(warnings[2]["elementIds"], [])
