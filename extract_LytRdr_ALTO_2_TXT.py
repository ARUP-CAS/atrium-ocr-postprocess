#!/usr/bin/env python3
"""
extract_LytRdr_ALTO_2_TXT.py

Step 1: Extract and reorder text from ALTO XML files using LayoutReader in parallel.
Fixed: Switched from word-level to line-level extraction. Trusts ABBYY's <TextLine>
       grouping to preserve tables and justified text structures.

(D13, atrium-project#84) A page that fails — an ALTO that cannot be read (parse_alto_xml),
or LayoutReader out of memory even at the smallest window — fails the stage: its text
from an earlier run is removed, its document gets no record, the paradata say `failed`
and the exit status is 1. A page whose text is already current is a resume.
"""

import argparse
import concurrent.futures
import configparser
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import torch
from tqdm import tqdm
from transformers import LayoutLMv3ForTokenClassification

import document_hook
from atrium_paradata import ParadataLogger, name_only

_SCRIPT_NAME = "extract_layoutreader"

# --- Path Setup to find 'v3' ---
script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.append(str(script_dir))
if str(script_dir.parent) not in sys.path:
    sys.path.append(str(script_dir.parent))

try:
    # Assumes you have the 'v3' folder from the LayoutReader repo available
    from v3.helpers import boxes2inputs, parse_logits, prepare_inputs
except ImportError:
    try:
        from layoutreader.v3.helpers import boxes2inputs, parse_logits, prepare_inputs
    except ImportError:
        print("\nCRITICAL ERROR: Could not import 'v3.helpers'.")
        print("Ensure the 'v3' folder from the LayoutReader repository is in your python path.")
        sys.exit(1)

# --- Configuration (read from config.txt [EXTRACT]) ---
CONFIG_PATH = os.getenv("LANGID_CONFIG", "setup/config.txt")


def _load_extract_config(config_path: str = CONFIG_PATH) -> dict:
    """Read LayoutReader extraction parameters from the [EXTRACT] section.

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
        "output_text_dir": get("OUTPUT_TXT_LR", "./data_samples/PAGE_TXT_LR"),
        "max_workers": getint("WORKERS_MAX_LR", 1),
        "lr_model": get("LR_MODEL", "hantian/layoutreader"),
        "chunk_size": getint("LR_CHUNK_SIZE", 350),
        "min_chunk_size": getint("LR_MIN_CHUNK_SIZE", 50),
    }


_CFG = _load_extract_config()
INPUT_CSV = _CFG["input_csv"]
OUTPUT_TEXT_DIR = _CFG["output_text_dir"]
MAX_WORKERS = _CFG["max_workers"]  # 1 for GPU, higher for CPU
LR_MODEL = _CFG["lr_model"]
LR_CHUNK_SIZE = _CFG["chunk_size"]
LR_MIN_CHUNK_SIZE = _CFG["min_chunk_size"]

# Global variables
model = None
device = None


def init_worker():
    """Initializer for worker processes."""
    global model, device

    # LIMIT THREADS: Crucial for CPU parallel inference stability
    torch.set_num_threads(4)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    os.environ["transformers_verbosity"] = "error"
    try:
        model = LayoutLMv3ForTokenClassification.from_pretrained(LR_MODEL)
        model.to(device)
        model.eval()
    except Exception as e:
        print(f"Failed to load model in worker: {e}")
        sys.exit(1)


def parse_alto_xml(xml_path):
    """Parses ALTO XML to extract unified TextLines and their collective bounding boxes.

    Strict, as the service's ``parse_alto_xml_lines(strict=True)`` (service/utils.py): a file that is
    not well-formed XML, has no <Page>, or whose <Page> WIDTH or HEIGHT is not a number raises
    ValueError, and the page fails (D13, atrium-project#84). It used to come back empty, and was
    written as an empty page and counted a success: a broken file read as a blank page. A page
    without text still comes back empty.
    """
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except Exception as e:
        raise ValueError(f"{xml_path} is not well-formed XML ({e})") from e

    ns = {"alto": root.tag.split("}")[0].strip("{")} if "}" in root.tag else {}

    def find_all(node, tag):
        return node.findall(f".//alto:{tag}", ns) if ns else node.findall(f".//{tag}")

    page = root.find(".//alto:Page", ns) if ns else root.find(".//Page")
    if page is None:
        raise ValueError(f"{xml_path} has no <Page> element, so it is not ALTO")

    # A missing size or coordinate counts as 0, as in the service (service/utils.parse_alto_xml_lines):
    # the page and its text are kept; it used to drop the page, or the String (atrium-project#72).
    try:
        page_w = int(float(page.attrib.get("WIDTH", 0)))
        page_h = int(float(page.attrib.get("HEIGHT", 0)))
    except (ValueError, TypeError) as e:
        raise ValueError(f"the <Page> of {xml_path} has a WIDTH or HEIGHT that is not a number ({e})") from e

    lines = []
    boxes = []

    text_lines_elements = find_all(root, "TextLine")
    for line_elem in text_lines_elements:
        line_text = ""
        # Initialize extremes for the unified line bounding box
        min_x, min_y = float("inf"), float("inf")
        max_x, max_y = float("-inf"), float("-inf")

        children = list(line_elem)
        for i, child in enumerate(children):
            tag_name = child.tag.split("}")[-1]

            if tag_name == "String":
                content = child.attrib.get("CONTENT")
                if not content:
                    continue

                # Get Hyphenation Ground Truth
                subs_type = child.attrib.get("SUBS_TYPE")
                subs_content = child.attrib.get("SUBS_CONTENT")

                try:
                    x = int(float(child.attrib.get("HPOS", 0)))
                    y = int(float(child.attrib.get("VPOS", 0)))
                    w = int(float(child.attrib.get("WIDTH", 0)))
                    h = int(float(child.attrib.get("HEIGHT", 0)))
                except (ValueError, TypeError):
                    continue

                # Expand the line's bounding box to encompass this string
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x + w)
                max_y = max(max_y, y + h)

                # Check for explicit hyphenation tag in ALTO
                has_hyp_tag = False
                if i + 1 < len(children):
                    next_child = children[i + 1]
                    next_tag = next_child.tag.split("}")[-1]
                    if next_tag == "HYP":
                        content += next_child.attrib.get("CONTENT", "-")
                        has_hyp_tag = True

                # --- Inject Ground Truth ---
                if subs_type == "HypPart1" and subs_content:
                    if not has_hyp_tag and not content.endswith("-"):
                        content += "-"
                    content = f"{content} {{{subs_content}}}"

                line_text += content

            elif tag_name == "SP":
                # Preserve native spaces provided by OCR engine
                line_text += " "

        line_text = line_text.strip()
        # Only append if we actually found valid text and coordinates
        if line_text and min_x != float("inf"):
            lines.append(line_text)
            boxes.append([min_x, min_y, max_x, max_y])

    return lines, boxes, (page_w, page_h)


def normalize_boxes(boxes, width, height):
    """Normalize boxes to 0-1000 scale."""
    normalized = []
    if width == 0 or height == 0:
        return [[0, 0, 0, 0] for _ in boxes]
    x_scale = 1000.0 / width
    y_scale = 1000.0 / height
    for box in boxes:
        x1, y1, x2, y2 = box
        nx1 = max(0, min(1000, int(round(x1 * x_scale))))
        ny1 = max(0, min(1000, int(round(y1 * y_scale))))
        nx2 = max(0, min(1000, int(round(x2 * x_scale))))
        ny2 = max(0, min(1000, int(round(y2 * y_scale))))
        normalized.append([nx1, ny1, nx2, ny2])
    return normalized


def post_process_text(ordered_lines, ordered_boxes):
    """
    Reconstructs text from reordered line elements.
    LayoutReader has sequenced the lines; we just need to join them logically.
    """
    if not ordered_lines:
        return ""

    # Calculate Median Height (Proxy for standard line height)
    if ordered_boxes:
        heights = [(b[3] - b[1]) for b in ordered_boxes]
        valid_heights = [h for h in heights if h > 5]
        if not valid_heights:
            valid_heights = heights
        median_height = np.median(valid_heights) if valid_heights else 10
    else:
        median_height = 10

    # Vertical distance to denote a new text block/paragraph.
    BLOCK_GAP_THRESHOLD = median_height * 1.5

    result_tokens = []
    prev_box = None

    for _i, (line_text, box) in enumerate(zip(ordered_lines, ordered_boxes, strict=True)):
        separator = ""

        if prev_box is None:
            separator = ""
        else:
            curr_top = box[1]
            prev_bottom = prev_box[3]
            vertical_gap = curr_top - prev_bottom

            # Logic: Should we start a new block or just a new line?

            # Case A: Reading order jumps UP (New Column or Page Reset)
            if vertical_gap < -median_height:
                separator = "\n\n"

            # Case B: Significant Drop (New Paragraph / Separated Text Area)
            elif vertical_gap > BLOCK_GAP_THRESHOLD:
                separator = "\n\n"

            # Case C: Standard Line Continuation
            else:
                separator = "\n"

        result_tokens.append(separator)
        result_tokens.append(line_text)
        prev_box = box

    final_text = "".join(result_tokens)
    return final_text.strip()


def extract_single_page(args):
    """Worker function to process one page."""
    file_id, page_id, xml_path_str, output_dir = args
    global model, device

    save_dir = Path(output_dir) / str(file_id)
    save_dir.mkdir(parents=True, exist_ok=True)
    txt_path = save_dir / f"{file_id}-{page_id}.txt"

    xml_path = Path(xml_path_str)
    # Basic fallback logic
    if not xml_path.exists():
        backup_xml_path = xml_path.parents[1] / "onepagers" / xml_path.name
        if backup_xml_path.exists():
            xml_path = backup_xml_path
        elif txt_path.exists():
            return True  # resume: the text exists and its ALTO is gone
        else:
            return False

    # Resume support: skip pages already extracted — unless the page's ALTO is newer
    # than its text (a re-split, changed input; #31 Phase 5).
    if document_hook.output_is_current(txt_path, [xml_path]):
        return True

    try:
        # 1. Parse content (Now yielding lines, not words)
        lines, boxes, (page_w, page_h) = parse_alto_xml(xml_path)

        if not lines:
            document_hook.write_text_if_changed(txt_path, "")
            return True

        # 2. Normalize boxes
        norm_boxes = normalize_boxes(boxes, page_w, page_h)

        full_ordered_lines = []
        full_ordered_boxes = []

        # 3. Process in Chunks
        # CHUNK_SIZE starts at 350, which will easily process entire pages in
        # one go since we are passing lines (not words).  On CUDA OOM the size
        # is halved and the failing chunk is retried; this repeats until either
        # the chunk succeeds or the size falls below the minimum safe threshold.
        CHUNK_SIZE = LR_CHUNK_SIZE
        MIN_CHUNK_SIZE = LR_MIN_CHUNK_SIZE

        i = 0
        while i < len(lines):
            chunk_lines = lines[i : i + CHUNK_SIZE]
            chunk_boxes = norm_boxes[i : i + CHUNK_SIZE]

            if not chunk_lines:
                i += CHUNK_SIZE
                continue

            try:
                inputs = boxes2inputs(chunk_boxes)
                inputs = prepare_inputs(inputs, model)

                for k, v in inputs.items():
                    if isinstance(v, torch.Tensor):
                        inputs[k] = v.to(device)

                with torch.no_grad():
                    logits = model(**inputs).logits.cpu().squeeze(0)

                # Reordering
                order_indices = parse_logits(logits, len(chunk_boxes))

                full_ordered_lines.extend([chunk_lines[idx] for idx in order_indices])
                full_ordered_boxes.extend([chunk_boxes[idx] for idx in order_indices])

                # Advance the cursor only after a successful chunk.
                i += CHUNK_SIZE

            except (torch.cuda.OutOfMemoryError, RuntimeError) as e:
                # Treat both explicit OOM and RuntimeErrors whose message
                # mentions "memory" as CUDA out-of-memory conditions.
                is_oom = isinstance(e, torch.cuda.OutOfMemoryError) or (
                    isinstance(e, RuntimeError) and "memory" in str(e).lower()
                )
                if not is_oom:
                    raise

                torch.cuda.empty_cache()
                CHUNK_SIZE = CHUNK_SIZE // 2

                if CHUNK_SIZE < MIN_CHUNK_SIZE:
                    # Even the smallest viable chunk triggers OOM: the page fails, as the service's
                    # request fails (LR_MIN_CHUNK_SIZE, effect `skipped`: D13, atrium-project#84).
                    # Its text in the ALTO's own order is the alto-tools method's, run on purpose.
                    print(
                        f"{file_id}-{page_id}: OOM even at chunk size {CHUNK_SIZE * 2} (min={MIN_CHUNK_SIZE}); "
                        "the page fails: LayoutReader could not order it (the ALTO order is the alto-tools method)."
                    )
                    return False

                print(f"OOM on {file_id}-{page_id}: retrying chunk at i={i} with reduced CHUNK_SIZE={CHUNK_SIZE}.")
                # Do NOT advance i — retry the same position with smaller chunk.

        # 4. Generate text
        final_text = post_process_text(full_ordered_lines, full_ordered_boxes)

        document_hook.write_text_if_changed(txt_path, final_text)  # unchanged text keeps its time (resume)

        return True

    except Exception as e:
        print(f"Error processing {file_id}-{page_id}: {e}")
        return False


def _parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract page text from split ALTO XML in LayoutReader reading order (--method layoutreader)."
    )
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
    # the stage's paradata too (D13).
    _logger = ParadataLogger(
        program="ocr-postprocess",
        config={
            "script": "extract_LytRdr_ALTO_2_TXT",
            "method": "layoutreader",
            "lr_model": name_only(str(LR_MODEL), local_only=True),
            "n_workers": MAX_WORKERS,
        },
        paradata_dir=document_hook.stage_paradata_dir(),
        output_types=["txt"],
        config_dir=str(Path(__file__).resolve().parent / "setup"),
    )
    _logger.log_component("layoutlmv3")  # CC BY-NC-SA 4.0 attaches to LR outputs
    # The reading order shaped the text: a parameter, under the service's key and value (/process).
    _logger.set_parameter("reading_order", "layoutreader")
    _total_inputs = 0

    try:
        if not Path(input_csv).exists():
            print(f"Error: {input_csv} not found.")
            _logger.fail(f"the page statistics CSV {os.path.basename(input_csv)} was not found")
            return 1

        df = document_hook.read_page_index(input_csv)  # (#31 Phase 5) `0001` stays `0001`
        print(f"Loaded {len(df)} pages to extract.")

        tasks = []
        for _, row in df.iterrows():
            # Ensure your CSV has these columns
            tasks.append((row["file"], row["page"], row["path"], OUTPUT_TEXT_DIR))
        if not tasks:
            # Before the model is loaded; the success rate below divided by zero here.
            return document_hook.no_pages_to_extract(_logger, input_csv)
        _total_inputs = len(tasks)

        use_cuda = torch.cuda.is_available()
        print(f"Device: {'CUDA' if use_cuda else 'CPU'}")

        _doc_cfg = configparser.ConfigParser()
        _doc_cfg.read(CONFIG_PATH, encoding="utf-8")
        _document_json_dir = document_hook.resolve_document_json_dir(_doc_cfg.get("DOCUMENT", "JSON_DIR", fallback=""))

        if use_cuda:
            # CUDA: Sequential execution
            print("CUDA detected: Running sequentially.")
            init_worker()
            results = []
            for task in tqdm(tasks, desc="Processing (GPU)"):
                results.append(extract_single_page(task))
        else:
            # CPU: Parallel execution
            print(f"CPU detected: Extracting with {MAX_WORKERS} workers...")
            with concurrent.futures.ProcessPoolExecutor(max_workers=MAX_WORKERS, initializer=init_worker) as executor:
                results = list(
                    tqdm(
                        executor.map(extract_single_page, tasks, chunksize=1), total=len(tasks), desc="Processing (CPU)"
                    )
                )

        if results:
            print(f"Extraction complete. Success rate: {sum(results) / len(results):.2%}")
        skips = document_hook.StageSkips(_logger)  # D13: a failed page fails the stage
        failed_docs = set()
        for t, r in zip(tasks, results, strict=True):
            if not r:
                skips.skip(t[2], "layoutreader processing failed")
                failed_docs.add(str(t[0]))
                # Nothing partial (D13): no text of this page from an earlier run, no record of its document.
                Path(document_hook.page_text_file(OUTPUT_TEXT_DIR, t[0], t[1])).unlink(missing_ok=True)
            else:
                _logger.log_success("txt")
        done = [t for t, r in zip(tasks, results, strict=True) if r]
        document_hook.name_files(
            _logger,
            [input_csv, *(t[2] for t in done)],
            [document_hook.page_text_file(OUTPUT_TEXT_DIR, t[0], t[1]) for t in done],
        )

        # The engine is the producer's paradata (record schema 2.0 has no `pages[].ocr`, D9).
        _logger.set_parameter("ocr_engine", f"layoutreader:{name_only(str(LR_MODEL), local_only=True)}")
        for doc_id, page_ids in document_hook.group_tasks_by_doc(tasks).items():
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
        status = skips.exit_status(_total_inputs)

    except BaseException as exc:  # a crash fails the stage's paradata too (D13)
        document_hook.stage_crashed(_logger, exc)
        raise
    finally:
        _logger.finalize(_total_inputs)
    return status


if __name__ == "__main__":
    sys.exit(main())
