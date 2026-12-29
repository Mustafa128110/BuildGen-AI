"""Serve the project-owned ResPlan checkpoint archive on the F01 JSON endpoint."""

import argparse
import hmac
import json
import os
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from zipfile import ZipFile

from shapely.errors import GEOSException


ARTIFACTS = (
    "native.safetensors", "training-prior.npz", "entrance.safetensors",
    "layout_view_model.py", "layout_template_prior.py", "spatial_layout_prior.py",
    "entrance_ranker.py", "retest_polygons.py", "placement_data.py", "evaluate_layouts.py",
)


class ResPlanModel:
    def __init__(self, directory):
        import torch
        from entrance_ranker import EntranceRanker
        from layout_view_model import LayoutViewModel, mix_learned_view
        from spatial_layout_prior import LayoutPrior, render

        torch.set_num_threads(2)
        self.prior = LayoutPrior(directory / "training-prior.npz")
        self.native = LayoutViewModel(directory / "native.safetensors", self.prior)
        self.entrance = EntranceRanker(directory / "entrance.safetensors", self.prior)
        self.mix = mix_learned_view
        self.render = render

    def generate(self, request):
        if (not isinstance(request, dict) or request.get("schema_version") != "buildgen-layout-1.0"
                or request.get("units") != "mm" or request.get("storeys") != 1
                or not isinstance(request.get("rooms"), list) or not 1 <= len(request["rooms"]) <= 100
                or not isinstance(request.get("entrances"), list) or len(request["entrances"]) > 100):
            raise ValueError("Expected a metric single-storey ResPlan request")
        spatial_prior = self.prior.predict(request)
        probabilities = self.mix(request, spatial_prior, self.native.predict(request), 0.62, 0.60)
        layout, checks, _ = self.render(request, probabilities, entrance_ranker=self.entrance, center_weight=1.25)
        if checks["overlapping_space_pairs"] or checks["spaces_outside_envelope"]:
            raise ValueError("ResPlan renderer failed containment or overlap checks")
        return layout


class LayoutHandler(BaseHTTPRequestHandler):
    timeout = 10

    def send_json(self, status, value):
        body = json.dumps(value, allow_nan=False, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/v1/layouts":
            self.send_json(404, {"error": "Unknown endpoint"})
            return
        if self.server.token and not hmac.compare_digest(
                self.headers.get("Authorization", "").encode(), f"Bearer {self.server.token}".encode()):
            self.send_json(401, {"error": "Invalid model service token"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= 1_048_576:
            self.send_json(400, {"error": "Invalid request length"})
            return
        try:
            request = json.loads(self.rfile.read(length))
            layout = self.server.model.generate(request)
        except (KeyError, TypeError, ValueError, GEOSException, RecursionError):
            self.send_json(422, {"error": "The model could not lay out this request"})
            return
        self.send_json(200, layout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    token = os.getenv("BUILDGEN_RESPLAN_TOKEN", "")
    if args.host not in {"localhost", "127.0.0.1"} and not token:
        parser.error("Set BUILDGEN_RESPLAN_TOKEN when binding beyond loopback.")

    with tempfile.TemporaryDirectory(prefix="buildgen-resplan-") as directory:
        directory = Path(directory).resolve()
        with ZipFile(args.bundle) as archive:
            for name in ARTIFACTS:
                (directory / name).write_bytes(archive.read(name))
        sys.path.insert(0, str(directory))
        try:
            model = ResPlanModel(directory)
            with HTTPServer((args.host, args.port), LayoutHandler) as server:
                server.token, server.model = token, model
                print(f"ResPlan serving at http://{args.host}:{server.server_port}/v1/layouts", flush=True)
                server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            sys.path.remove(str(directory))


if __name__ == "__main__":
    main()
