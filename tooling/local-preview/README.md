# Local two-model preview

This Windows development launcher opens BuildGen in a loopback-only guest session with temporary in-memory projects. It uses Qwen2.5-7B-Instruct for chat and the checked-in BuildGen ResPlan 70/30 bundle for layout generation. The regular signed-in deployment uses the [application setup](../../README.md).

From the repository root, prepare the three application environments.

```powershell
python -m venv backend/.venv
& backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
python -m venv tooling/.venv
& tooling/.venv/Scripts/python.exe -m pip install -r tooling/resplan-requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
```

Use the [llama.cpp b6500 Windows CPU release](https://github.com/ggml-org/llama.cpp/releases/tag/b6500) and extract `llama-b6500-bin-win-cpu-x64.zip` so that `local-artifacts/qwen-7b/llama-b6500/llama-server.exe` exists. The verified archive SHA-256 is `73e00267e852e666a6fce2c3fb7a2603dd1934a37259f3f45c2c1b6983fa605a`.

Download the [official Qwen Q4_K_M weights](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/tree/main). The range downloader places the two GGUF shards in `local-artifacts/qwen-7b/staging-ranges/` and verifies Qwen's published checksums.

```powershell
& backend/.venv/Scripts/python.exe -B tooling/local-preview/download_ranges.py
& backend/.venv/Scripts/python.exe -B tooling/local-preview/start_live_preview.py
```

Open [http://127.0.0.1:3011/studio?design=1](http://127.0.0.1:3011/studio?design=1) after the launcher reports ready. It serves Qwen privately on port 8087. Use `--preview-port` and `--qwen-port` if those ports are already in use. Set `BUILDGEN_RESPLAN_PYTHON` to use a compatible worker environment at a different path.

Run the smoke test in a separate terminal while the preview is running. If you changed the app port, set `BUILDGEN_LIVE_PREVIEW_URL` to its origin. The test expects the model on port 8087.

```powershell
& backend/.venv/Scripts/python.exe -B tooling/local-preview/test_live_preview.py
```

The smoke test checks Qwen's reply and structured brief, requests a real ResPlan candidate, and verifies the saved revision. Successful Qwen turns took around 80 seconds each on the original CPU workstation.
