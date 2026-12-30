# BuildGen model research

The research workspace holds the ResPlan preprocessing workflow and a [first cloud training run](training/README.md). The source dataset releases and their accompanying licences remain in `../dataset/`.

## Data locations

| Path relative to `research/` | Contents |
| --- | --- |
| `data/resplan/extracted/all.jsonl` | Original extracted records for all 17,000 plans |
| `data/resplan/segregated/` | Original aligned input/output files, rejected subsets and manifest |
| `data/resplan/training/polygon/all.jsonl` | All 17,000 prepared polygon-format pairs |
| `data/resplan/training/polygon/all.inputs.jsonl` | Aligned polygon-format model inputs |
| `data/resplan/training/polygon/all.outputs.jsonl` | Aligned polygon-format model outputs |
| `data/resplan/training/buildgen/baseline/` | Initial editor-format conversion and rejection log |
| `data/resplan/training/buildgen/improved/` | Improved conversion containing 7,151 editor-compatible training pairs and its rejection log |
| `data/resplan/training/sft/` | Conversational training, validation, test and augmented files, with duplicate-family and token-length audits |
| `data/resplan/benchmarks/` | Stratified preprocessing benchmark and rejection evidence |

Each JSONL record carries its source plan ID and dataset split. Polygon-format training data includes 13,053 training, 1,632 validation, 1,632 test and 683 augmented records. Metric coordinates use the estimated source scale. BuildGen's editor format has additional geometry constraints, so its conversion results are maintained separately.

## Run from the project root

Use the existing ResPlan virtual environment. Keeping it in its original location avoids breaking its installed interpreter and packages.

```powershell
$python = '.\dataset\ResPlan\.venv\Scripts\python.exe'

# Inspect the original dataset.
& $python .\research\preprocessing\inspect_resplan.py

# Rebuild the complete extraction and separated source records.
& $python .\research\preprocessing\extract_resplan.py --split all
& $python .\research\preprocessing\segregate_resplan.py

# Rebuild all 17,000 polygon-format training pairs.
& $python .\research\preprocessing\generate_training_data.py

# Generate only the train split when preparing an individual training file.
& $python .\research\preprocessing\generate_training_data.py --format polygon --split train

# Prepare the compact Qwen prompt-completion data and audit its token lengths.
& $python .\research\preprocessing\prepare_training_dataset.py
```

SFT preparation identifies duplicate families using normalized semantic room masks and rotation, mirror and scale-invariant layout features. Detected candidate families remain together, with test taking priority over validation and training. Augmented layouts retain a separate file and their detected family assignment. Noisy conditioning-envelope traces may be simplified within a 0.5% symmetric area-difference budget; the exact source outline remains in the polygon dataset. The split and token-length manifest records the complete export without truncation. The first tokenizer run downloads the public Qwen tokenizer files; use `--skip-token-count` when formatting offline without a tokenizer.

To recreate or extend the editor-compatible conversion, use the BuildGen format explicitly. For example, retry the baseline acceptance and rejection results into a new destination:

```powershell
& $python .\research\preprocessing\generate_training_data.py --format buildgen `
  --retry-from .\research\data\resplan\training\buildgen\baseline\train.jsonl `
  --output .\research\data\resplan\training\buildgen\experimental\train.jsonl
```

The existing environment has the research dependencies installed. When creating a new local environment, install `research/requirements.txt`. A cloud GPU training environment can have its own training-specific dependency configuration.

## Future work locations

- `configs/` for reproducible model and dataset experiment configurations.
- `training/` for fine-tuning and inference scripts.
- `evaluation/` for held-out evaluation, duplicate detection and spatial metrics.
- `checkpoints/` for model weights and adapter checkpoints.
- `runs/` for experiment logs and metrics.
