"""Run a single-GPU QLoRA smoke test on a packaged BuildGen SFT sample."""

import argparse
import hashlib
import json
import math
from pathlib import Path


MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"
# Matches the tokenizer snapshot used for the repository's ResPlan SFT audit.
MODEL_REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"


def encode_example(row, tokenizer, max_tokens):
    prompt_text = tokenizer.apply_chat_template(row["prompt"], tokenize=False, add_generation_prompt=True)
    full_text = tokenizer.apply_chat_template(row["prompt"] + row["completion"], tokenize=False)
    prompt_ids = tokenizer.encode(prompt_text, add_special_tokens=False, truncation=False, verbose=False)
    input_ids = tokenizer.encode(full_text, add_special_tokens=False, truncation=False, verbose=False)
    prompt_length = len(prompt_ids)
    audited_lengths = row["token_count"]
    if (
        input_ids[:prompt_length] != prompt_ids
        or not prompt_length < len(input_ids) <= max_tokens
        or prompt_length != audited_lengths["prompt"]
        or len(input_ids) != audited_lengths["total"]
    ):
        raise ValueError(f"Plan {row['plan_id']} does not match its audited prompt boundary or token budget")
    return {
        "input_ids": input_ids,
        "attention_mask": [1] * len(input_ids),
        "labels": [-100] * prompt_length + input_ids[prompt_length:],
    }


def load_split(path, tokenizer, max_tokens, expected_count):
    with path.open(encoding="utf-8") as source:
        examples = [encode_example(json.loads(line), tokenizer, max_tokens) for line in source]
    if not examples or len(examples) != expected_count:
        raise ValueError(f"{path} has {len(examples)} records. Expected {expected_count} from the bundle manifest.")
    return examples


def trim_prompt_logits(batch):
    labels = batch["labels"]
    # The token just before the first supervised token predicts that token.
    first = int((labels != -100).any(dim=0).nonzero()[0].item())
    start = max(first - 1, 0)
    return {**batch, "labels": labels[:, start:], "logits_to_keep": labels.shape[1] - start}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--initial-adapter-dir", type=Path, help="Use an adapter already present on the training runtime")
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--checkpoint-steps", type=int, default=0, help="Save resumable checkpoints every N optimizer steps")
    parser.add_argument("--keep-checkpoints", type=int, help="Limit the number of resumable checkpoints to keep")
    parser.add_argument("--completion-logits", action="store_true", help="Project only the logits used by completion loss")
    parser.add_argument("--train-batch-size", type=int, choices=(1, 2), default=1)
    parser.add_argument("--resume-from-checkpoint", type=Path, help="Resume from a checkpoint in the output directory")
    args = parser.parse_args()
    if args.checkpoint_steps < 0 or args.epochs < 1 or not math.isfinite(args.learning_rate) or args.learning_rate <= 0:
        parser.error("Use positive epochs and learning rate and a nonnegative checkpoint interval")
    if args.keep_checkpoints is not None and args.keep_checkpoints < 1:
        parser.error("Keep at least one checkpoint")
    if args.resume_from_checkpoint:
        if not args.resume_from_checkpoint.is_dir() or args.resume_from_checkpoint.resolve().parent != args.output_dir.resolve():
            parser.error("The resume checkpoint must be a directory directly inside --output-dir")
        if (args.output_dir / "metrics.json").exists():
            parser.error("The run already finished. Use a new output directory for further training.")
    elif args.output_dir.exists():
        parser.error(f"Choose a new --output-dir: {args.output_dir}")

    import torch

    gpu_count = torch.cuda.device_count()
    if gpu_count != 1:
        parser.exit(1, f"Expected one NVIDIA CUDA GPU. PyTorch found {gpu_count}. Select a GPU runtime in Colab.\n")
    gpu = torch.cuda.get_device_name(0)
    print(f"Training on {gpu}")

    from peft import LoraConfig, PeftConfig, PeftModel, TaskType, get_peft_model, prepare_model_for_kbit_training
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        DataCollatorForSeq2Seq,
        Trainer,
        TrainingArguments,
        set_seed,
    )

    manifest = json.loads((args.data_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest["tokenizer"] != MODEL_ID:
        raise ValueError(f"The bundle needs a token audit for {MODEL_ID}")
    set_seed(manifest["seed"])
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, revision=MODEL_REVISION, token=False)
    template_hash = hashlib.sha256(tokenizer.chat_template.encode()).hexdigest()
    if template_hash != manifest["chat_template_sha256"]:
        raise ValueError("The pinned Qwen chat template differs from the one used for the SFT audit")

    max_tokens = manifest["max_tokens"]
    train = load_split(args.data_dir / "train.jsonl", tokenizer, max_tokens, manifest["train_count"])
    validation = load_split(args.data_dir / "validation.jsonl", tokenizer, max_tokens, manifest["validation_count"])
    print(f"Loaded {len(train)} training and {len(validation)} validation examples, up to {max_tokens} tokens each")

    initial_adapter = manifest.get("initial_adapter")
    if args.initial_adapter_dir:
        if initial_adapter:
            raise ValueError("The bundle already specifies an initial adapter")
        parent_metrics = json.loads((args.initial_adapter_dir / "metrics.json").read_text(encoding="utf-8"))
        initial_adapter = {"archive": args.initial_adapter_dir.name, "train_count": parent_metrics["train_count"],
                           "global_step": parent_metrics["global_step"]}
        manifest["initial_adapter"] = initial_adapter
    if initial_adapter:
        adapter_dir = args.initial_adapter_dir or args.data_dir / initial_adapter["path"]
        config = PeftConfig.from_pretrained(adapter_dir)
        if config.base_model_name_or_path != MODEL_ID or config.revision != MODEL_REVISION:
            raise ValueError("The initial adapter was trained against a different base model or revision")

    args.output_dir.mkdir(parents=True, exist_ok=args.resume_from_checkpoint is not None)
    use_bf16 = torch.cuda.is_bf16_supported(including_emulation=False)
    compute_dtype = torch.bfloat16 if use_bf16 else torch.float16
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        revision=MODEL_REVISION,
        token=False,
        use_safetensors=True,
        dtype=compute_dtype,
        attn_implementation="sdpa",
        device_map={"": 0},
        quantization_config=BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=compute_dtype,
        ),
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=False)
    if initial_adapter:
        model = PeftModel.from_pretrained(model, adapter_dir, config=config, is_trainable=True)
        print(f"Continuing adapter from {initial_adapter['archive']} with a fresh optimizer")
    else:
        model = get_peft_model(
            model,
            LoraConfig(task_type=TaskType.CAUSAL_LM, target_modules="all-linear", r=8, lora_alpha=16),
            revision=MODEL_REVISION,
        )
    model.print_trainable_parameters()

    training_args = TrainingArguments(
        output_dir=str(args.output_dir),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.train_batch_size,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=max(1, min(4, len(train)) // args.train_batch_size),
        group_by_length=args.train_batch_size > 1,
        learning_rate=args.learning_rate,
        optim="adamw_torch",
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        fp16=not use_bf16,
        bf16=use_bf16,
        prediction_loss_only=True,
        label_names=["labels"],
        logging_steps=1,
        logging_nan_inf_filter=False,
        save_strategy="steps" if args.checkpoint_steps else "no",
        save_steps=args.checkpoint_steps or 500,
        save_total_limit=args.keep_checkpoints,
        report_to="none",
        seed=manifest["seed"],
    )
    collator = DataCollatorForSeq2Seq(tokenizer, pad_to_multiple_of=8, label_pad_token_id=-100)

    def collate(examples):
        batch = collator(examples)
        return trim_prompt_logits(batch) if args.completion_logits else batch

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train,
        eval_dataset=validation,
        processing_class=tokenizer,
        data_collator=collate,
    )
    before = trainer.evaluate()["eval_loss"]
    result = trainer.train(resume_from_checkpoint=str(args.resume_from_checkpoint) if args.resume_from_checkpoint else None)
    after = trainer.evaluate()["eval_loss"]
    if not all(math.isfinite(loss) for loss in (before, result.training_loss, after)):
        raise RuntimeError("Training or validation produced a non-finite loss")

    trainer.save_model()
    metrics = {
        **manifest,
        "base_model": MODEL_ID,
        "base_model_revision": MODEL_REVISION,
        "gpu": gpu,
        "torch_version": torch.__version__,
        "compute_dtype": str(compute_dtype),
        "global_step": result.global_step,
        "epochs": args.epochs,
        "learning_rate": args.learning_rate,
        "train_loss": result.training_loss,
        "validation_loss_before": before,
        "validation_loss_after": after,
    }
    if args.completion_logits:
        metrics["completion_logits"] = True
    if args.train_batch_size > 1:
        metrics["train_batch_size"] = args.train_batch_size
    metrics_json = json.dumps(metrics, indent=2, allow_nan=False)
    (args.output_dir / "metrics.json").write_text(metrics_json + "\n", encoding="utf-8")
    print(metrics_json)


if __name__ == "__main__":
    main()
