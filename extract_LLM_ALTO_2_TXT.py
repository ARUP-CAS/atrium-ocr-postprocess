#!/usr/bin/env python3
"""
extract_LLM_ALTO_2_TXT.py

Extract text from Page Images using GLM-4v (Multimodal LLM).
Refactored to fix ChatGLMConfig errors and input formatting.

(D13, atrium-project#84) A page whose image is missing or that the model gives no
text for fails the stage: its text from an earlier run is removed, its document gets
no record, the paradata say `failed` and the exit status is 1, as for a missing page
statistics CSV. A page whose text is already current is a resume.
"""

import argparse
import configparser
import os
import sys
from pathlib import Path

import pandas as pd
import torch
from PIL import Image, ImageFile, ImageOps
from tqdm import tqdm
from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

import document_hook
from atrium_paradata import ParadataLogger, name_only

_SCRIPT_NAME = "extract_llm"

# --- Configuration (read from config.txt [EXTRACT]) ---
CONFIG_PATH = os.getenv("LANGID_CONFIG", "setup/config.txt")


def _load_extract_config(config_path: str = CONFIG_PATH) -> dict:
    """Read GLM extraction parameters from the [EXTRACT] section.

    Falls back to the previous hardcoded defaults when the file or a key is
    missing so the script still runs without a config file.
    """
    cfg = configparser.ConfigParser()
    cfg.read(config_path, encoding="utf-8")
    has = cfg.has_section("EXTRACT")

    def get(key, default):
        return cfg.get("EXTRACT", key, fallback=default) if has else default

    def getint(key, default):
        return cfg.getint("EXTRACT", key, fallback=default) if has else default

    return {
        "input_csv": get("INPUT_CSV", "test_alto_stats.csv"),
        "output_text_dir": get("OUTPUT_TXT_LLM", "./data_samples/PAGE_TXT_LLM"),
        "model_path": get("LLM_MODEL", "THUDM/glm-4v-9b"),
        "max_workers": getint("WORKERS_MAX_LLM", 1),
        "max_resolution": getint("LLM_MAX_RESOLUTION", 1344),
        "max_new_tokens": getint("LLM_MAX_NEW_TOKENS", 4096),
        "prompt": get("LLM_PROMPT", "OCR: Transcribe all text on this page exactly as it appears."),
    }


_CFG = _load_extract_config()
INPUT_CSV = _CFG["input_csv"]
OUTPUT_TEXT_DIR = _CFG["output_text_dir"]
MODEL_PATH = _CFG["model_path"]
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
MAX_WORKERS = _CFG["max_workers"]  # referenced by the paradata logger config
MAX_NEW_TOKENS = _CFG["max_new_tokens"]
LLM_PROMPT = _CFG["prompt"]

# Image settings
MAX_RESOLUTION = _CFG["max_resolution"]
ImageFile.LOAD_TRUNCATED_IMAGES = True
Image.MAX_IMAGE_PIXELS = None


def trim_whitespace(image, padding=20):
    """Crops the image to content bounding box."""
    try:
        gray = ImageOps.grayscale(image)
        inverted = ImageOps.invert(gray)
        bbox = inverted.getbbox()
        if bbox:
            left, upper, right, lower = bbox
            width, height = image.size
            left = max(0, left - padding)
            upper = max(0, upper - padding)
            right = min(width, right + padding)
            lower = min(height, lower + padding)
            return image.crop((left, upper, right, lower))
    except Exception:
        pass
    return image


def resize_if_huge(image, max_dim=MAX_RESOLUTION):
    """Downscales image if too large."""
    width, height = image.size
    longest_side = max(width, height)
    if longest_side > max_dim:
        scale = max_dim / longest_side
        new_size = (int(width * scale), int(height * scale))
        return image.resize(new_size, Image.Resampling.LANCZOS)
    return image


def load_model():
    print(f"Loading tokenizer from {MODEL_PATH}...")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH, trust_remote_code=True)

    print(f"Loading configuration from {MODEL_PATH}...")
    config = AutoConfig.from_pretrained(MODEL_PATH, trust_remote_code=True)

    # --- FIX 1: Patch Tokenizer ---
    if not hasattr(tokenizer, "batch_encode_plus"):

        def patched_batch_encode_plus(batch_text_or_text_pairs, **kwargs):
            return tokenizer(batch_text_or_text_pairs, **kwargs)

        tokenizer.batch_encode_plus = patched_batch_encode_plus

    # --- FIX 2: Patch Config for Architecture ---
    if not hasattr(config, "num_hidden_layers"):
        config.num_hidden_layers = getattr(config, "num_layers", 40)

    # --- FIX 3: Patch Config for Init ---
    if not hasattr(config, "max_length"):
        config.max_length = getattr(config, "seq_length", 8192)

    print(f"Loading model from {MODEL_PATH}...")
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_PATH, config=config, trust_remote_code=True, torch_dtype=torch.bfloat16, low_cpu_mem_usage=True
    ).to(DEVICE)

    # --- FIX 4: Cleanup Config for Generation ---
    # 1. Remove max_length to prevent the "modified config" error
    if hasattr(model.config, "max_length"):
        del model.config.max_length

    # 2. Silence warnings about 'temperature' and 'top_p' being used with do_sample=False
    # We explicitly unset them in the model's internal generation config
    model.generation_config.temperature = None
    model.generation_config.top_p = None

    model.eval()
    return tokenizer, model


def extract_single_page_glm(tokenizer, model, image_path):
    try:
        # 1. Load & Preprocess
        image = Image.open(image_path).convert("RGB")
        image = trim_whitespace(image)
        image = resize_if_huge(image)

        # 2. Construct Chat Input
        messages = [{"role": "user", "image": image, "content": LLM_PROMPT}]

        # 3. Format Inputs
        inputs = tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True, return_tensors="pt", return_dict=True
        ).to(DEVICE)

        # 4. Generate
        with torch.no_grad():
            outputs = model.generate(
                **inputs,
                max_new_tokens=MAX_NEW_TOKENS,
                do_sample=False,  # Deterministic (Greedy Search)
                pad_token_id=tokenizer.eos_token_id,
                eos_token_id=tokenizer.eos_token_id,
            )

        # 5. Decode
        input_length = inputs["input_ids"].shape[1]
        output_tokens = outputs[:, input_length:]

        generated_text = tokenizer.decode(output_tokens[0], skip_special_tokens=True)

        return generated_text

    except Exception as e:
        if "CUDA out of memory" in str(e):
            print(f"⚠️ OOM Error on {image_path}: the page fails.")
            torch.cuda.empty_cache()
        else:
            print(f"⚠️ Error processing {image_path}: {e}")
        return None


def _parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Transcribe page images with GLM-4V (--method glm).")
    parser.add_argument(
        "--input-csv",
        default=None,
        help=f"Page statistics CSV to extract (default: [EXTRACT].INPUT_CSV, now {INPUT_CSV}).",
    )
    return parser.parse_args(argv)


def main(argv=None):
    # (#31 Phase 5) --input-csv: run_pipeline passes its --input-csv here too.
    input_csv = _parse_args(argv).input_csv or INPUT_CSV

    # The logger first: a page list that is missing or empty, or a model that does not load, fails
    # the stage's paradata too (D13). MAX_WORKERS is a module-level constant.
    _logger = ParadataLogger(
        program="ocr-postprocess",
        config={
            "script": "extract_LLM_ALTO_2_TXT",
            "method": "glm",
            "llm_model": name_only(str(MODEL_PATH), local_only=True),
            "n_workers": MAX_WORKERS,
        },
        paradata_dir=document_hook.stage_paradata_dir(),
        output_types=["txt"],
        config_dir=str(Path(__file__).resolve().parent / "setup"),
    )
    _logger.log_component("glm4v_9b")  # glm-4 (non-commercial) attaches to GLM outputs
    # _total_inputs is the total number of pages in the CSV; a page already on disk is a resume
    # (named among the files, neither a success nor a failure), a page that fails is a failure.
    _total_inputs = 0
    skips = document_hook.StageSkips(_logger)  # D13: a failed page fails the stage
    failed_docs = set()

    read: list = [input_csv]
    written: list = []
    try:
        if not os.path.exists(input_csv):
            # Non-zero, as the other extractors: the pipeline stops here (it used to exit 0).
            print(f"Error: {input_csv} not found.")
            _logger.fail(f"the page statistics CSV {os.path.basename(input_csv)} was not found")
            return 1

        df = document_hook.read_page_index(input_csv)  # (#31 Phase 5) `0001` stays `0001`
        if df.empty:
            # Before GLM is loaded: an empty page list costs no model download.
            return document_hook.no_pages_to_extract(_logger, input_csv)
        has_image_col = "image_path" in df.columns
        _total_inputs = len(df)

        tokenizer, model = load_model()

        Path(OUTPUT_TEXT_DIR).mkdir(parents=True, exist_ok=True)
        print(f"Starting extraction for {len(df)} pages on {DEVICE}...")

        _doc_cfg = configparser.ConfigParser()
        _doc_cfg.read(CONFIG_PATH, encoding="utf-8")
        _document_json_dir = document_hook.resolve_document_json_dir(_doc_cfg.get("DOCUMENT", "JSON_DIR", fallback=""))

        for _, row in tqdm(df.iterrows(), total=len(df)):
            file_id = row["file"]
            page_id = row["page"]

            # --- Path Logic ---
            if has_image_col and pd.notna(row["image_path"]):
                image_path = Path(row["image_path"].replace(".alto", ""))
            else:
                xml_path = Path(row["path"])
                image_dir = xml_path.parent
                page_str = str(page_id).zfill(2)
                filename = f"{file_id}-{page_str}.png"
                image_path = image_dir / filename

            # --- Validation ---
            if not image_path.exists():
                backup_image_path = image_path.parents[1] / "onepagers" / image_path.name
                if backup_image_path.exists():
                    image_path = backup_image_path
                else:
                    skips.skip(str(image_path), "image file not found")
                    failed_docs.add(str(file_id))
                    # Nothing partial (D13): no text of this page from an earlier run, no record of its document.
                    Path(document_hook.page_text_file(OUTPUT_TEXT_DIR, file_id, page_id)).unlink(missing_ok=True)
                    continue

            # --- Output Check ---
            save_dir = Path(OUTPUT_TEXT_DIR) / str(file_id)
            save_dir.mkdir(parents=True, exist_ok=True)
            txt_path = save_dir / f"{file_id}-{page_id}.txt"

            # Resume — unless the page image is newer than its text (#31 Phase 5).
            if document_hook.output_is_current(txt_path, [image_path]):
                read.append(image_path)
                written.append(txt_path)
                continue

            # --- Inference ---
            text = extract_single_page_glm(tokenizer, model, image_path)

            if text:
                _logger.log_success("txt")
                document_hook.write_text_if_changed(txt_path, text)  # unchanged text keeps its time (resume)
                read.append(image_path)
                written.append(txt_path)
            else:
                skips.skip(str(image_path), "failed to extract text with GLM")
                failed_docs.add(str(file_id))
                txt_path.unlink(missing_ok=True)  # an earlier run's text of this page is stale now

        _tasks = list(zip(df["file"], df["page"], strict=False))
        # The engine is the producer's paradata (record schema 2.0 has no `pages[].ocr`, D9).
        _logger.set_parameter("ocr_engine", f"glm:{name_only(str(MODEL_PATH), local_only=True)}")
        document_hook.name_files(_logger, read, written)
        for doc_id, page_ids in document_hook.group_tasks_by_doc(_tasks).items():
            if doc_id in failed_docs:
                continue
            pages, content = document_hook.pages_and_content_from_text(OUTPUT_TEXT_DIR, doc_id, page_ids)
            document_hook.write_document_block(
                _document_json_dir,
                doc_id,
                merge_blocks={"pages": pages} if pages else None,
                set_blocks={"content": content} if pages else None,
                logger=_logger,
            )

        print("Done.")
        status = skips.exit_status(_total_inputs)
    except BaseException as exc:  # a crash fails the stage's paradata too (D13)
        document_hook.stage_crashed(_logger, exc)
        raise
    finally:
        _logger.finalize(_total_inputs)
    return status


if __name__ == "__main__":
    sys.exit(main())
