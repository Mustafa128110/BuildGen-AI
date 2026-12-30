"""Resume the two official Qwen 7B GGUF files using verified HTTP byte ranges."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import file_digest, sha256
from pathlib import Path
import re
from time import sleep
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2] / "local-artifacts/qwen-7b/staging-ranges"
HUB = "https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/main"
FILES = {
    "qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf": "dfce12e3862a5283ccfb88221b48480e58745165de856439950d0f22590580db",
    "qwen2.5-7b-instruct-q4_k_m-00002-of-00002.gguf": "539cf93f78e887edea1c04e2d7d8cdaca9d01dae9c9025bcb8accbe29df3d72a",
}
MIB = 1024**2


def response_for(name, begin, end, mirror):
    if mirror:
        url = "https://www.modelscope.cn/api/v1/models/Qwen/Qwen2.5-7B-Instruct-GGUF/repo?Revision=master&FilePath=" + name
    else:
        url = f"{HUB}/{name}?download=true&part={begin}"
    return urlopen(Request(url, headers={"Range": f"bytes={begin}-{end}", "Accept-Encoding": "identity"}), timeout=28)


def remote_size(name, mirror):
    with response_for(name, 0, 0, mirror) as response:
        match = re.fullmatch(r"bytes 0-0/(\d+)", response.headers.get("Content-Range", ""))
        if response.status != 206 or match is None:
            raise RuntimeError(f"The download server did not confirm a partial response for {name}.")
        return int(match[1])


def fetch_part(name, begin, end, size, part, mirror):
    length = end - begin + 1
    if part.is_file() and part.stat().st_size == length:
        return length
    partial = part.with_suffix(".partial")
    for attempt in range(3):
        try:
            with response_for(name, begin, end, mirror) as response, partial.open("wb") as outfile:
                if response.status != 206 or response.headers.get("Content-Range") != f"bytes {begin}-{end}/{size}":
                    raise RuntimeError(f"Unexpected byte-range response for {name} at {begin}.")
                while block := response.read(MIB):
                    outfile.write(block)
            if partial.stat().st_size != length:
                raise OSError(f"Incomplete transfer for {name} at {begin}.")
            partial.replace(part)
            return length
        except (OSError, RuntimeError) as error:
            if attempt == 2:
                raise RuntimeError(f"Could not fetch bytes {begin}-{end} of {name}.") from error
            sleep(attempt + 1)


def download(name, expected_digest, chunk_size, workers, mirror):
    target = ROOT / name
    if target.is_file():
        with target.open("rb") as data:
            if file_digest(data, "sha256").hexdigest() == expected_digest:
                print(f"Verified existing {name}", flush=True)
                return
    size = remote_size(name, mirror)
    print(f"Downloading {name} ({size / MIB:.0f} MiB)", flush=True)
    part_folder = ROOT / f"{name}.parts"
    part_folder.mkdir(exist_ok=True)
    work = [(start, min(start + chunk_size, size) - 1, part_folder / f"{start}.part")
            for start in range(0, size, chunk_size)]
    transferred = 0
    last_report = -64 * MIB
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(fetch_part, name, start, end, size, part, mirror) for start, end, part in work]
        for job in as_completed(jobs):
            try:
                transferred += job.result()
            except Exception:
                for pending in jobs:
                    pending.cancel()
                raise
            if transferred - last_report >= 64 * MIB or transferred == size:
                print(f"{transferred / MIB:.0f} / {size / MIB:.0f} MiB checked", flush=True)
                last_report = transferred
    checksum = sha256()
    assembled = target.with_suffix(".assembling")
    with assembled.open("wb") as output:
        for _, _, part in work:
            with part.open("rb") as data:
                while block := data.read(MIB):
                    checksum.update(block)
                    output.write(block)
    if checksum.hexdigest() != expected_digest:
        raise RuntimeError(f"The downloaded file does not match Qwen's published checksum: {name}")
    assembled.replace(target)
    for _, _, part in work:
        part.unlink()
    print(f"Verified {name}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunk-mib", type=int, default=4, choices=(1, 2, 4, 8, 16))
    parser.add_argument("--workers", type=int, default=8, choices=range(1, 13))
    parser.add_argument("--mirror", action="store_true")
    parser.add_argument("--first-shard-only", action="store_true")
    options = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    items = tuple(FILES.items())
    for filename, digest in items[:1] if options.first_shard_only else reversed(items):
        download(filename, digest, options.chunk_mib * MIB, options.workers, options.mirror)
