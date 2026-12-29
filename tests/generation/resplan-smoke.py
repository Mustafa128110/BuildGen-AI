"""Run a confirmed brief through the local ResPlan worker and candidate geometry adapter."""

import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from buildgen_api.brief_contracts import StructuredBrief
from buildgen_api.generation import produce_layout
from buildgen_api.generation_geometry import source_checks
from buildgen_api.plan_geometry import PlanGeometry


def check_worker(worker):
    fixture = ROOT / "tests/requirements/fixtures/canonical.json"
    source = json.loads(fixture.read_text(encoding="utf-8"))
    start = worker.stdout.readline()
    if not start.startswith("ResPlan serving at "):
        raise RuntimeError("The ResPlan worker failed to start")
    with patch.dict(os.environ, {
        "BUILDGEN_GENERATION_MODE": "resplan",
        "BUILDGEN_RESPLAN_ENDPOINT": start.strip().removeprefix("ResPlan serving at "),
        "BUILDGEN_RESPLAN_SERVING_RELEASE": "resplan-smoke",
    }):
        for entrance in (None, source["rooms"][0]["id"]):
            brief = StructuredBrief.model_validate(source | {"entranceRoomId": entrance})
            plan, mapping, method, provenance = asyncio.run(produce_layout(brief))
            assert method == "resplan" and provenance["outputSchema"] == "buildgen-layout-1.0"
            assert len(plan.rooms) == len(brief.rooms) and len(plan.entrances) == int(entrance is not None)
            assert PlanGeometry.model_validate_json(plan.model_dump_json()) == plan
            checks = source_checks(plan, brief, mapping)
            assert checks["structural"] == "pass" and not checks["warnings"]
            print(f"{method}: {len(mapping)} room IDs, {len(plan.entrances)} entrances, valid saved geometry")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-python", required=True)
    parser.add_argument("--bundle", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="buildgen-smoke-") as directory:
        env = os.environ | {"TMP": directory, "TEMP": directory, "TMPDIR": directory}
        with subprocess.Popen(
            [args.model_python, "-B", str(ROOT / "tooling/serve-resplan.py"), "--port", "0", "--bundle", str(args.bundle)],
            stdout=subprocess.PIPE, text=True, env=env,
        ) as worker:
            try:
                check_worker(worker)
            finally:
                worker.terminate()
                worker.wait(timeout=10)


if __name__ == "__main__":
    main()
