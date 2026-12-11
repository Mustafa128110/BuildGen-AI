# Object diagram · Two-room canonical fixture

**Status:** fixture used by the application and tests.

**Print:** A4 landscape.

| Instance | Selected values and links |
| --- | --- |
| `example : PlanGeometry` | `schemaVersion = 1`, `units = mm`, plot corners `(0,0)`, `(10000,0)`, `(10000,8000)`, `(0,8000)`. Contains two rooms, one wall and one opening. |
| `room-living : Room` | Type `living`, corners `(500,500)`, `(5000,500)`, `(5000,6500)`, `(500,6500)`. |
| `room-kitchen : Room` | Type `kitchen`, corners `(5000,500)`, `(8500,500)`, `(8500,6500)`, `(5000,6500)`. |
| `wall-partition : Wall` | Starts at `(5000,500)`, ends at `(5000,6500)`, 150 mm thick and 2800 mm tall. |
| `door-kitchen : Opening` | Kind `door`, host `wall-partition`, offset 1050 mm, width 900 mm, height 2100 mm, sill 0 mm. |

Use composition links from the plan to its elements and an association from the door to its host wall. Coordinates show geometry values. The fixture carries no database revision identities until saved.

[Fixture](../../../../frontend/src/features/plan-revisions/data/two-room-plan.json) · [Geometry contract](../../../../backend/buildgen_api/plan_geometry.py)
