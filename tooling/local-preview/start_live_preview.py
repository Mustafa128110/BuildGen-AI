"""Serve verified local Qwen weights and start the loopback-only BuildGen preview."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
from subprocess import CREATE_NO_WINDOW, Popen
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen

from download_ranges import FILES, ROOT as STAGED


DIRECTORY = STAGED.parent
WEB = Path(__file__).resolve().parents[2]
MODEL_ID = "Qwen/Qwen2.5-7B-Instruct"
LLAMA = DIRECTORY / "llama-b6500/llama-server.exe"


def verify(path, expected):
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != expected:
            raise RuntimeError(f"Model weight checksum mismatch for {path.name}.")


def await_model(wait_seconds):
    first, second = FILES
    deadline = monotonic() + wait_seconds
    while not (STAGED / first).is_file():
        if monotonic() >= deadline:
            raise TimeoutError("The remaining verified Qwen shard did not arrive.")
        sleep(2)
    if not (STAGED / second).is_file():
        verify(DIRECTORY / second, FILES[second])
        os.link(DIRECTORY / second, STAGED / second)
    verify(STAGED / first, FILES[first])
    return STAGED / first


def await_json(url, process, seconds, predicate):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Local service exited before it was ready at {url}.")
        try:
            with urlopen(url, timeout=3) as body:
                if predicate(json.load(body)):
                    return
        except (URLError, OSError, ValueError):
            pass
        sleep(1)
    raise TimeoutError(f"Local service did not become ready at {url}.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--qwen-port", type=int, default=8087)
    cli.add_argument("--preview-port", type=int, default=3011)
    cli.add_argument("--wait-seconds", type=int, default=3600)
    args = cli.parse_args()
    preview = None
    print("Waiting for the verified Qwen weights.", flush=True)
    model = await_model(args.wait_seconds)
    print("Weights verified. Starting Qwen 7B.", flush=True)
    llama_args = [str(LLAMA), "--model", str(model), "--alias", MODEL_ID, "--host", "127.0.0.1", "--port", str(args.qwen_port),
                  "--threads", "2", "--threads-batch", "4", "--ctx-size", "8192", "--parallel", "1", "--n-gpu-layers", "0",
                  "--timeout", "265", "--no-webui"]
    with (DIRECTORY / "llama-server.log").open("ab") as llama_log:
        qwen = Popen(llama_args, stdout=llama_log, stderr=llama_log, creationflags=CREATE_NO_WINDOW)
    try:
        await_json(f"http://127.0.0.1:{args.qwen_port}/health", qwen, 180, lambda body: body.get("status") == "ok")
        await_json(f"http://127.0.0.1:{args.qwen_port}/v1/models", qwen, 10,
                   lambda body: any(item.get("id") == MODEL_ID for item in body.get("data", [])))
        print(f"Qwen 7B ready on port {args.qwen_port}.", flush=True)
        preview_args = [str(WEB / "backend/.venv/Scripts/python.exe"), "-B",
                        str(WEB / "tooling/local-preview/preview.py"), "--port", str(args.preview_port),
                        "--qwen-port", str(args.qwen_port)]
        with (DIRECTORY / "live-preview.log").open("ab") as preview_log:
            preview = Popen(preview_args, stdout=preview_log, stderr=preview_log, creationflags=CREATE_NO_WINDOW)
        origin = f"http://127.0.0.1:{args.preview_port}"
        await_json(f"{origin}/api/auth/session", preview, 90, lambda body: body.get("success") is True)
        print(f"BuildGen live chat preview ready at {origin}/studio?design=1", flush=True)
        while qwen.poll() is None and preview.poll() is None:
            sleep(2)
    finally:
        for process in (preview, qwen):
            if process and process.poll() is None:
                process.terminate()
                process.wait(timeout=12)


if __name__ == "__main__":
    main()
