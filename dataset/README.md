# BuildGen source datasets

The project uses the original datasets for offline preparation, training, and evaluation. Restore source copies at the paths below before running the [research pipeline](../research/README.md). The [released ResPlan worker bundle](../research/runs/buildgen-resplan-70-30-final-models.zip) is ready for inference without the source corpora.

| Source | Local location | BuildGen use |
| --- | --- | --- |
| [ResPlan](https://github.com/m-agour/ResPlan) | `dataset/ResPlan/ResPlan.pkl` | Primary vector dataset for preprocessing, fine-tuning experiments, and production ResPlan training. The release metadata, source split, reader, notebook, and license are in [ResPlan](ResPlan/README.md). |
| [RPlan via Graph2Plan](https://github.com/HanHan55/Graph2plan) | `dataset/RPlan/Network/` and `dataset/RPlan/Interface/` | Cross-dataset transfer experiments. See [prepare_rplan_transfer.py](../research/training/prepare_rplan_transfer.py) and its command options for the source archive needed by a specific run. |
| [CubiCasa5K](https://github.com/CubiCasa/CubiCasa5k) | `dataset/cubicasa5k/cubicasa5k/` and `dataset/cubicasa5k/cubicasa5k_coco/` | Visual floor-plan dataset retained for future image-input work. The local split lists are under [cubicasa5k](cubicasa5k/cubicasa5k). |

BuildGen's generated JSONL lives under `research/data/resplan/` on the research workstation. The split and preprocessing manifests in that directory document the inputs and effective partitions. Training packages, checkpoints, and evaluation evidence are under `research/runs/` and `research/checkpoints/`.

The Qwen2.5-7B weights are third-party model files fetched separately. The [local model guide](../tooling/local-preview/README.md) lists the exact release and on-disk locations. Keep workstation virtual environments, model caches, and credentials in local storage.
