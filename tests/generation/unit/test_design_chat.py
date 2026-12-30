import json
from pathlib import Path
import unittest
from unittest.mock import patch

from buildgen_api.design_chat import DesignChatUnavailable, DesignReply, DesignTurn, complete_design_turn, expand_brief


BRIEF = json.loads((Path(__file__).resolve().parents[2] / "requirements/fixtures/canonical.json").read_text())
ENDPOINT = "http://127.0.0.1:8123/v1/chat/completions"


class DesignChatTests(unittest.TestCase):
    def test_compact_rooms_expand_with_stable_ids_and_preserve_explicit_ids(self):
        compact = {"name": "Small home", "plotWidthMm": 10000, "plotDepthMm": 8000,
                   "rooms": ["bedroom", "bedroom", {"id": "bedroom-1", "type": "bedroom", "minWidthMm": 3000}, "bath"],
                   "entranceRoomId": "bedroom-1"}
        reply = DesignReply.model_validate(expand_brief({"reply": "Here is the design.", "brief": compact}))
        self.assertEqual([room.id for room in reply.brief.rooms], ["bedroom-2", "bedroom-3", "bedroom-1", "bath-1"])
        self.assertEqual(reply.brief.rooms[2].minWidthMm, 3000)
        self.assertEqual(reply.brief.entranceRoomId, "bedroom-1")

    def test_qwen_receives_prior_draft_and_conversation_and_returns_valid_brief(self):
        turn = DesignTurn.model_validate({"draft": BRIEF, "messages": [
            {"role": "assistant", "content": "Would you like a patio?"},
            {"role": "user", "content": "Keep the layout as it is."},
        ]})
        payload = {"choices": [{"message": {"content": json.dumps({"reply": "Here’s the design so far.", "brief": BRIEF})}}]}
        with patch.dict("os.environ", {"APP_ENV": "development", "BUILDGEN_QWEN_CHAT_ENDPOINT": ENDPOINT}), \
                patch("buildgen_api.design_chat.post_json", return_value=json.dumps(payload).encode()) as post:
            reply = complete_design_turn(turn)
        self.assertEqual(reply.brief.plotWidthMm, BRIEF["plotWidthMm"])
        endpoint, body, *_ = post.call_args.args
        self.assertEqual(endpoint, ENDPOINT)
        self.assertEqual(body["model"], "Qwen/Qwen2.5-7B-Instruct")
        self.assertIn(BRIEF["rooms"][0]["id"], body["messages"][1]["content"])
        self.assertEqual(body["messages"][-1], {"role": "user", "content": "Keep the layout as it is."})

    def test_invalid_brief_is_not_forwarded_to_the_browser(self):
        turn = DesignTurn.model_validate({"messages": [{"role": "user", "content": "I need two bedrooms."}]})
        invalid_brief = {**BRIEF, "entranceRoomId": "unknown-room"}
        payload = {"choices": [{"message": {"content": json.dumps({"reply": "Here is the brief.", "brief": invalid_brief})}}]}
        with patch.dict("os.environ", {"APP_ENV": "development", "BUILDGEN_QWEN_CHAT_ENDPOINT": ENDPOINT}), \
                patch("buildgen_api.design_chat.post_json", return_value=json.dumps(payload).encode()), \
                self.assertRaises(DesignChatUnavailable):
            complete_design_turn(turn)

    def test_plain_http_endpoint_is_restricted_to_local_development(self):
        turn = DesignTurn.model_validate({"messages": [{"role": "user", "content": "I need two bedrooms."}]})
        with patch.dict("os.environ", {"APP_ENV": "production", "BUILDGEN_QWEN_CHAT_ENDPOINT": ENDPOINT}), \
                patch("buildgen_api.design_chat.post_json") as post, self.assertRaises(DesignChatUnavailable):
            complete_design_turn(turn)
        post.assert_not_called()
