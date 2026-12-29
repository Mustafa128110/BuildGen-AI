import asyncio
import json
import threading
import unittest
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from psycopg import OperationalError

from buildgen_api.brief_contracts import GenerationBriefError, StructuredBrief, require_generation_brief
from buildgen_api.generation import GenerateCandidate, GenerationError, generate_candidate, produce_layout
from buildgen_api.generation_catalogue import retrieve
from buildgen_api.generation_geometry import UnusableOutput, adapt_rectangles, source_checks
from buildgen_api.generation_provider import DATA, MODEL, MODEL_REVISION, QwenProvider
from buildgen_api.revision_store import MissingResource


BRIEF = json.loads((Path(__file__).resolve().parents[2] / "requirements/fixtures/canonical.json").read_text())
RAW = (DATA / "fixture-v1.json").read_text()
CATALOGUE = json.loads((DATA / "catalogue-v1.json").read_text())


class GenerationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.brief = StructuredBrief.model_validate(BRIEF)

    def test_exact_rectangles_and_intent(self):
        geometry, mapping = adapt_rectangles(RAW, self.brief)
        self.assertEqual(geometry.plot[2], (10001, 8000))
        self.assertEqual(geometry.rooms[0].polygon, [(0, 0), (3000, 0), (3000, 4200), (0, 4200)])
        self.assertEqual(mapping, {room.id: room.id for room in self.brief.rooms})
        self.assertEqual(geometry.walls + geometry.openings, [])
        checks = source_checks(geometry, self.brief, mapping)
        self.assertEqual(checks["relationshipIntent"][0]["kind"], "direct_door")
        self.assertEqual(set(checks["checks"].values()), {"unknown"})

    def test_invalid_output_and_reviewable_warnings(self):
        initial = json.loads(RAW)["rooms"][0]
        invalid = ["{", '{"schemaVersion":1,"rooms":[]}', RAW.replace('"schemaVersion": 1', '"schemaVersion": 2')]
        for change in ({"width": 0}, {"x": 0.5}, {"x": 999999}, {"roomRef": "unrequested"}, {}):
            invalid.append(json.dumps({"schemaVersion": 1, "rooms": [initial, initial | change] if not change else [initial | change]}))
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(UnusableOutput):
                adapt_rectangles(raw, self.brief)
        geometry, mapping = adapt_rectangles(json.dumps({"schemaVersion": 1, "rooms": [initial | {"x": -1}]}), self.brief)
        self.assertEqual({w["code"] for w in source_checks(geometry, self.brief, mapping)["warnings"]},
                         {"room_outside_plot", "missing_required_room", "missing_room_instance"})

    def test_unsupported_legacy_and_malformed_briefs(self):
        for payload, code in [({"name": "Legacy", "plotWidthMm": 3000, "plotDepthMm": 4000}, "legacy_brief"), (BRIEF | {"schemaVersion": 2}, "unsupported_brief"),
                              (BRIEF | {"rooms": []}, "malformed_brief")]:
            with self.subTest(code=code), self.assertRaises(GenerationBriefError) as caught:
                require_generation_brief(payload)
            self.assertEqual(caught.exception.data["code"], code)

    async def test_brief_preflight_never_calls_provider_or_catalogue_on_error(self):
        owner_id, plan_id, project_id = uuid4(), uuid4(), uuid4()
        request = GenerateCandidate(briefVersionId=uuid4(), baseRevisionId=None, requestId=uuid4())
        plan = {"id": plan_id, "projectId": project_id, "head_revision_id": None}
        database = AsyncMock()
        rejected = [
            ({"brief": {"name": "Legacy", "plotWidthMm": 3000, "plotDepthMm": 4000}}, GenerationBriefError),
            ({"brief": BRIEF | {"schemaVersion": 2}}, GenerationBriefError),
            ({"brief": BRIEF | {"rooms": []}}, GenerationBriefError),
            (MissingResource(), MissingResource),
            (OperationalError("brief read unavailable"), OperationalError),
        ]
        for brief_or_error, expected in rejected:
            provider = Mock()
            if isinstance(brief_or_error, Exception):
                brief_read = AsyncMock(side_effect=brief_or_error)
            else:
                brief_read = AsyncMock(return_value=brief_or_error)
            with (self.subTest(expected=expected, brief=brief_or_error),
                  patch("buildgen_api.generation.connect", AsyncMock(return_value=database)),
                  patch("buildgen_api.generation.owned_plan", AsyncMock(return_value=plan)),
                  patch("buildgen_api.generation.store.lock_operation", AsyncMock(return_value=True)),
                  patch("buildgen_api.generation.brief_in_project", brief_read),
                  patch("buildgen_api.generation.retrieve") as catalogue):
                with self.assertRaises(expected):
                    await generate_candidate(owner_id, plan_id, request, provider)
                provider.assert_not_called()
                catalogue.assert_not_called()

    def test_catalogue_gate_and_ranking(self):
        _, mapping, evidence = retrieve(self.brief)
        self.assertEqual(mapping["bedroom-east"], "zone-east")
        self.assertEqual(evidence["eligibility"]["preferredMatches"], 1)
        self.assertIn("bath-door", evidence["eligibility"]["relationships"][0]["elementIds"])
        entries = deepcopy(CATALOGUE["entries"])
        entry = entries[0]
        lower = deepcopy(entry)
        lower["id"] = "a-without-preference"
        lower["geometry"]["walls"].pop(0)
        tie = deepcopy(entry)
        tie["id"] = "a-with-preference"
        self.assertEqual(retrieve(self.brief, {"release": "test", "entries": [entry, lower, tie]})[2]["entryId"], tie["id"])
        wrong_bounds = deepcopy(BRIEF)
        wrong_bounds["rooms"][0]["minAreaMm2"] = 20_000_000
        for changed in (BRIEF | {"plotWidthMm": 10000}, wrong_bounds, BRIEF | {"rooms": BRIEF["rooms"][:1], "relationships": []}):
            self.assertIsNone(retrieve(StructuredBrief.model_validate(changed)))
        invalid_entries = []
        for change in ("missing-door", "invalid-host", "nonrectangular", "overlap", "outside", "window"):
            invalid = deepcopy(entry)
            geometry = invalid["geometry"]
            if change == "missing-door":
                geometry["openings"].clear()
            elif change == "invalid-host":
                geometry["openings"][0]["wallId"] = "missing"
            elif change == "window":
                geometry["openings"][0]["kind"] = "window"
            else:
                geometry["rooms"][0]["polygon"] = {
                    "nonrectangular": [[0, 0], [3000, 0], [3000, 4200], [1500, 4200], [1500, 2000], [0, 2000]],
                    "overlap": [[100, 0], [3100, 0], [3100, 4200], [100, 4200]],
                    "outside": [[-100, 0], [2900, 0], [2900, 4200], [-100, 4200]],
                }[change]
            invalid_entries.append(invalid)
        for entry in invalid_entries:
            with self.subTest(geometry=entry["geometry"]):
                self.assertIsNone(retrieve(self.brief, {"release": "test", "entries": [entry]}))

    async def test_timeout_and_no_layout(self):
        class Slow:
            async def generate(self, brief, timeout):
                await asyncio.sleep(1)
        with patch.dict("os.environ", {"BUILDGEN_GENERATION_PROVIDER_SECONDS": ".1"}):
            _, _, method, provenance = await asyncio.wait_for(produce_layout(self.brief, Slow), .8)
        self.assertEqual((method, provenance["fallbackReason"]), ("retrieved", "timed_out"))
        with self.assertRaises(GenerationError) as caught:
            await produce_layout(self.brief, lambda: None, {"release": "empty", "entries": []})
        self.assertEqual(caught.exception.data["code"], "no_usable_layout")

    async def test_loopback_transport_uses_exact_brief_and_pin(self):
        captured = []
        class Stub(BaseHTTPRequestHandler):
            def do_POST(self):
                captured.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                reply = json.dumps({"choices": [{"message": {"content": RAW}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

            def log_message(self, *_):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Stub) as server:
            worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
            worker.start()
            try:
                adapter = QwenProvider(f"http://127.0.0.1:{server.server_port}/v1/chat/completions",
                                       "loopback-stub-v1", "stub", loopback_test=True)
                _, _, method, provenance = await produce_layout(self.brief, lambda: adapter)
            finally:
                server.shutdown()
                worker.join()
        self.assertEqual(method, "prompted")
        self.assertEqual(provenance["modelRevision"], MODEL_REVISION)
        path, body = captured[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(body["model"], MODEL)
        self.assertEqual(json.loads(body["messages"][1]["content"]), BRIEF)
        self.assertIn("Structured fields take precedence", body["messages"][0]["content"])
