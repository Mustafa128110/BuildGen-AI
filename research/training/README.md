# First cloud training run

Use Google Colab with a single NVIDIA GPU to fine-tune a Qwen2.5-1.5B-Instruct LoRA adapter on the existing BuildGen ResPlan SFT export. The default run uses one epoch, 32 training examples and 8 validation examples, with up to 4,096 tokens per example. The bundle samples one plan per eligible duplicate family and keeps the existing train and validation assignments. Longer examples are skipped so the assistant's floor-plan JSON stays complete. [Qwen model card](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct)

## 1. Create the upload bundle locally

Run this command from the BuildGen project root in PowerShell.

```powershell
python .\research\training\package_smoke_run.py
```

This reads the existing audited SFT files and creates `research/runs/buildgen-smoke.zip`. The ZIP contains the selected training and validation rows, training script, cloud dependencies, run manifest and ResPlan licence notice. The sampler uses only the Python standard library. You can use `--output` to give a second bundle a new filename. [ResPlan source](https://github.com/m-agour/ResPlan)

## 2. Open a GPU notebook and upload the ZIP

Select **Runtime → Change runtime type → Hardware accelerator → T4 GPU**, save the setting, and connect. You can also use another NVIDIA GPU offered by Colab. Free GPU availability varies. The following cell should print a GPU name before you upload the ZIP. [Open Google Colab](https://colab.research.google.com/)

```python
import torch

gpu_count = torch.cuda.device_count()
print("PyTorch CUDA version:", torch.version.cuda)
print("CUDA GPUs:", gpu_count)
if gpu_count:
    print(torch.cuda.get_device_name(0))
```

If the count is zero after selecting T4, make sure Colab has finished connecting and rerun the check. If it stays zero, save any files you need from `/content`, then use **Runtime → Disconnect and delete runtime** and reconnect with T4 selected. Check CUDA again before uploading. [Colab runtime FAQ](https://research.google.com/colaboratory/faq.html)

In a second cell, run the upload picker and select `buildgen-smoke.zip`. If you previously uploaded it to a CPU runtime, check the Files panel and upload the same ZIP again if it is missing from `/content` after switching runtimes.

```python
from google.colab import files

_ = files.upload()
```

## 3. Install the dependencies and train

Run this cell. If you gave the ZIP a different name, use that name in the `unzip` command.

```bash
%%bash
set -e
python -c 'import sys, torch; sys.exit(None if torch.cuda.device_count() == 1 else "Select a Colab runtime with one NVIDIA GPU before installing dependencies.")'
unzip -o /content/buildgen-smoke.zip -d /content/buildgen-smoke
cd /content/buildgen-smoke
python -m pip install -q -r requirements-cloud.txt
python -u train_smoke.py --output-dir /content/buildgen-smoke-result
```

The script uses Colab's CUDA-enabled PyTorch and downloads the public Qwen base model. It measures validation loss before and after training, and calculates loss on assistant completions with prompt and padding tokens masked. Colab's preinstalled `diffusers` and `gradio` may report a `huggingface-hub` version conflict during installation. This run uses neither package and can continue if installation succeeds and the training script starts. If you retry after a run created the output directory, use a fresh path and update the download cell. If you hit a GPU memory limit, create a new bundle with `--max-tokens 3072 --output .\research\runs\buildgen-smoke-3072.zip` and use that ZIP in the upload and training steps. [Hugging Face QLoRA guide](https://huggingface.co/docs/peft/main/developer_guides/quantization)

## 4. Download the result

```python
import shutil
from google.colab import files

result = shutil.make_archive(
    "/content/buildgen-smoke-result", "zip", "/content/buildgen-smoke-result"
)
files.download(result)
```

The result ZIP contains `adapter_model.safetensors`, the adapter configuration, the tokenizer, and `metrics.json`. Check for finite validation losses and eight optimizer steps with the default counts. This run checks that the training path works. Assessing generated floor-plan validity requires a separate evaluation. Download the result before disconnecting because Colab runtimes are temporary. [Colab FAQ](https://research.google.com/colaboratory/faq.html)

## Continue training and check generated layouts

Use the first run's bundle and result ZIP to select 128 new training families, 16 validation plans, and 8 test plans. This command caps complete examples at 3,584 tokens and packages the prior LoRA weights for continuation.

```powershell
python .\research\training\package_smoke_run.py --train-count 128 --validation-count 16 `
  --test-count 8 --max-tokens 3584 --seed 43 --previous-bundle .\research\runs\buildgen-smoke.zip `
  --initial-adapter-zip .\research\checkpoints\buildgen-smoke-result.zip `
  --output .\research\runs\buildgen-expanded.zip
```

Upload `buildgen-expanded.zip` to the GPU runtime and wait for the upload to finish. Run this code cell to continue from the saved adapter with a fresh optimizer and evaluate the resulting checkpoint on the bundled test prompts.

```bash
%%bash
set -e
unzip -q /content/buildgen-expanded.zip -d /content/buildgen-expanded
cd /content/buildgen-expanded
python -m pip install -q -r requirements-cloud.txt
python -u train_smoke.py --output-dir /content/buildgen-expanded-result
python -u evaluate_layouts.py --adapter-dir /content/buildgen-expanded-result \
  --output-dir /content/buildgen-expanded-result/evaluation
```

`evaluation/summary.json` reports strict JSON parsing, the `plan_local` coordinate system, expected fields and units, requested room and entrance IDs and types, and valid closed GeoJSON room polygons with positive area. The evaluator saves the raw completions alongside the summary. These checks cover output structure and individual room geometry. Measurements, room overlap, and building-envelope fit require separate checks.

## Scale up while keeping the same holdout

Repeat `--previous-bundle` for each completed training round and pass `--reuse-holdout` to keep the validation and test records identical across runs.

```powershell
python .\research\training\package_smoke_run.py --train-count 256 --max-tokens 3584 --seed 44 `
  --previous-bundle .\research\runs\buildgen-smoke.zip `
  --previous-bundle .\research\runs\buildgen-expanded.zip `
  --reuse-holdout .\research\runs\buildgen-expanded.zip --output .\research\runs\buildgen-256.zip
```

On the same Colab runtime, unpack the new bundle and point its runner at the previous adapter directory. The runner saves resumable checkpoints every 16 optimizer steps and writes a ZIP of the final adapter, tokenizer, and metrics. If a run is interrupted and its runtime files are still available, pass `--resume-from-checkpoint` with the most recent complete checkpoint inside the output directory.

```bash
%%bash
set -e
unzip -q /content/buildgen-256.zip -d /content/buildgen-256
python -u /content/buildgen-256/run_colab_training.py \
  --initial-adapter-dir /content/buildgen-expanded-result \
  --output-dir /content/buildgen-256-result
```

To run the constrained polygon retest after training, pass `--polygon-retest-script /content/buildgen-polygon-retest/retest_polygons.py` where the previous retest scripts and their dependencies are installed. The retest writes its own ZIP next to its output directory.

## Fine-tune on room placement targets

Prepare placement labels from interior points in the reference rooms and entrances. The script normalizes the envelope to a 0–255 grid, includes requested sizes and connectivity as input, and trains on the short ordered list of points. It audits token counts again because placement examples have a different prompt and completion. Validation uses the same 16 plan families with placement labels, and the eight test records are copied byte for byte.

```powershell
$python = '.\dataset\ResPlan\.venv\Scripts\python.exe'
$tokenizer = '.\research\.cache\huggingface\models--Qwen--Qwen2.5-1.5B-Instruct\snapshots\989aa7980e4cf806f80c7fef2b1adb7bc71aa306'
& $python .\research\training\prepare_placement_bundle.py --train-count 512 `
  --previous-bundle .\research\runs\buildgen-smoke.zip --previous-bundle .\research\runs\buildgen-expanded.zip `
  --previous-bundle .\research\runs\buildgen-256.zip --holdout-bundle .\research\runs\buildgen-256.zip `
  --tokenizer-dir $tokenizer --output .\research\runs\buildgen-placement-512.zip
```

On the GPU runtime with the 256-plan adapter and previous test proposals, use the packaged training and evaluation scripts. The runtime needs the existing cloud dependencies and `lm-format-enforcer==0.11.3`.

```bash
%%bash
set -e
unzip -q /content/buildgen-placement-512.zip -d /content/buildgen-placement-512
cd /content/buildgen-placement-512
python -u run_colab_training.py --initial-adapter-dir /content/buildgen-256-result \
  --epochs 2 --checkpoint-steps 32 --output-dir /content/buildgen-placement-512-adapter
python -u evaluate_placements.py --data-dir . --adapter-dir /content/buildgen-placement-512-adapter \
  --baseline-adapter-dir /content/buildgen-256-result \
  --baseline-proposals-dir /content/buildgen-256-result/polygon-retest \
  --output-dir /content/buildgen-placement-512-retest
```

The report compares the previous workflow, the prior adapter with the new normalized prompt, and the placement-trained adapter with that same prompt. Each comparison scores the model's points directly against the reference polygons before constructing layouts. Distance is measured to the corresponding reference room and expressed as a percentage of the envelope diagonal. The report also records valid layout geometry and the renderer's agreement with the placement points.
