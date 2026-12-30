"""Smoke test local Qwen chat through a saved revision from the real ResPlan worker."""

import argparse
import json
import os
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


ORIGIN = os.getenv("BUILDGEN_LIVE_PREVIEW_URL", "http://127.0.0.1:3011")
MODEL = "Qwen/Qwen2.5-7B-Instruct"


def request(path, payload=None, origin=ORIGIN, timeout=12):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {} if data is None else {"Content-Type": "application/json", "Origin": origin}
    with urlopen(Request(origin + path, data=data, headers=headers), timeout=timeout) as response:
        return json.load(response)


def ready():
    deadline = monotonic() + 3600
    while monotonic() < deadline:
        try:
            models = request("/v1/models", origin="http://127.0.0.1:8087", timeout=2)
            if any(model.get("id") == MODEL for model in models["data"]):
                return request("/api/auth/session", timeout=2)["success"]
        except (OSError, URLError, ValueError):
            sleep(3)
    raise TimeoutError("The live preview did not start.")


def turn(history, content, draft=None):
    history.append({"role": "user", "content": content})
    start = monotonic()
    response = request("/api/v1/design-chat", {"messages": history, "draft": draft}, timeout=250)
    history.append({"role": "assistant", "content": response["reply"]})
    print(f"Qwen turn took {monotonic() - start:.1f} seconds. {response['reply']}", flush=True)
    return response.get("brief")


try:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--follow-up-only", action="store_true", help="Continue the first live Qwen smoke-test turn.")
    options = parser.parse_args()
    print("Waiting for the live BuildGen preview.", flush=True)
    assert ready()
    history = []
    initial = "I’m planning a small single-storey home, but I’m still figuring out what rooms I need."
    if options.follow_up_only:
        history = [{"role": "user", "content": initial}, {"role": "assistant", "content":
                    "Sure, let's start with the basics. For a small single-storey home, we typically include essential rooms like a living area, kitchen, one or two bedrooms, and a bathroom. Do you want to include a terrace for outdoor space, or any other specific rooms like a study or a guest room?"}]
        proposed = None
    else:
        proposed = turn(history, initial)
    brief = turn(history, "Let's use a 10 by 8 metre footprint with two bedrooms, a bathroom and a kitchen.", proposed)
    assert brief is not None, "Qwen did not return a structured brief for the explicit room list."
    assert (brief["plotWidthMm"], brief["plotDepthMm"]) == (10000, 8000), brief
    assert sorted(room["type"] for room in brief["rooms"]) == ["bath", "bedroom", "bedroom", "kitchen"], brief
    project = request("/api/v1/projects", {"name": "Qwen live smoke check"})
    plan = project["plans"][0]
    version = request(f"/api/v1/projects/{project['id']}/brief-versions", {**brief, "confirmationId": str(uuid4())})
    plan_path = f"/api/v1/plans/{plan['id']}"
    candidate = request(plan_path + "/candidates", {"briefVersionId": version["id"], "baseRevisionId": None, "requestId": str(uuid4())})
    assert candidate["method"] == "resplan" and len(candidate["geometry"]["rooms"]) == 4
    revision = request(plan_path + "/revisions", {"briefVersionId": version["id"], "baseRevisionId": None,
                       "candidateId": candidate["candidateId"], "geometry": candidate["geometry"]})
    assert request(plan_path)["head"]["id"] == revision["id"]
    print("Verified: real Qwen chat retained the conversation, generated the brief, and ResPlan drew and saved four requested rooms.", flush=True)
except HTTPError as error:
    print(f"HTTP {error.code}: {error.read().decode('utf-8', errors='replace')}", flush=True)
    raise
