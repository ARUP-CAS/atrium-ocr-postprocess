#!/usr/bin/env python3
"""
extract_ALTO_2_TXT.py
Step 3 (alto-tools method): Extract text from ALTO XML files in parallel.

Uses the CPU extractor vendored in `alto_tools.py` — the `alto-tools -t` code
path, copied from https://github.com/cneud/alto-tools (Apache-2.0). Output text
lines are written verbatim except for end-of-line hyphenation, which is repaired
by joining a word split across two lines back into its full form.

History / fixes
---------------
* (#1) extract_single_page previously ran alto-tools but never wrote the result;
  it now captures the extracted text, de-hyphenates, and writes the .txt file.
* (#2) main() now wraps execution in try/finally, records every produced file via
  log_success("txt"), logs failures via log_skip, and always finalize()s so the
  alto-tools stage emits a paradata JSON like the other extraction methods.
* (#50) the `alto-tools` CLI subprocess (and the `shutil.which` guard that fenced
  it) is replaced by a direct call into the vendored `alto_tools` module, so the
  published image no longer resolves a `git+` dependency at run time. The
  extracted text is byte-identical to the CLI's stdout — see
  tests/test_alto_tools.py.
* (D13, atrium-project#84) a page that fails fails the stage: its text from an
  earlier run is removed, its document gets no record, the paradata say `failed`
  and the exit status is 1. A page whose text is already current is a resume.
"""

import argparse
import concurrent.futures
import configparser
import os
import sys
from pathlib import Path

from tqdm import tqdm

import alto_tools
import document_hook
from atrium_paradata import ParadataLogger
from text_util import join_hyphenated_lines

_SCRIPT_NAME = "extract_alto2txt"

CONFIG_PATH = os.getenv("LANGID_CONFIG", "setup/config.txt")


def _load_extract_config(config_path: str = CONFIG_PATH) -> dict:
    """Read extraction parameters from the [EXTRACT] section of the config.

    Falls back to the previous hardcoded defaults when the file or a key is
    missing, so the script keeps working without a config present.
    MAX_WORKERS keeps honouring the MAX_WORKERS env var as the final override.
    """
    cfg = configparser.ConfigParser()
    cfg.read(config_path, encoding="utf-8")

    def get(key, default):
        return cfg.get("EXTRACT", key, fallback=default) if cfg.has_section("EXTRACT") else default

    workers_default = cfg.getint("EXTRACT", "WORKERS_MAX", fallback=16) if cfg.has_section("EXTRACT") else 16
    return {
        "input_csv": get("INPUT_CSV", "test_alto_stats.csv"),
        "output_text_dir": get("OUTPUT_TXT", "./data_samples/PAGE_TXT"),
        "max_workers": int(os.getenv("MAX_WORKERS", workers_default)),
    }


_CFG = _load_extract_config()
INPUT_CSV = _CFG["input_csv"]
OUTPUT_TEXT_DIR = _CFG["output_text_dir"]
MAX_WORKERS = _CFG["max_workers"]


def extract_single_page(args: tuple) -> bool:
    """Worker: extract one page with robust de-hyphenation. Returns success."""
    file_id, page_id, xml_path, output_dir = args

    save_dir = Path(output_dir) / str(file_id)
    save_dir.mkdir(parents=True, exist_ok=True)
    txt_path = save_dir / f"{file_id}-{page_id}.txt"

    # Resume support: skip pages already extracted — unless the page's ALTO is newer
    # than its text (a re-split, changed input; #31 Phase 5).
    if document_hook.output_is_current(txt_path, [xml_path]):
        return True

    # (#50) Run extraction in-process via the vendored `alto-tools -t` code path.
    # Any failure — unparseable XML, an unregistered namespace, a reading order
    # this extractor cannot follow — is a failed page, which fails the stage (D13).
    try:
        extracted = alto_tools.text_from_file(str(xml_path))
    except Exception:
        return False

    # (#1) Persist the result — previously the output was discarded.
    # The service's reading_order=alto joins them the same way (atrium-project#72).
    page_text = join_hyphenated_lines(extracted or "")
    try:
        document_hook.write_text_if_changed(txt_path, page_text)  # unchanged text keeps its time (resume)
    except OSError:
        return False
    return True


def _parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract page text from split ALTO XML with the vendored alto-tools (--method alto-tools)."
    )
    parser.add_argument(
        "--input-csv",
        default=None,
        help=f"Page statistics CSV to extract (default: [EXTRACT].INPUT_CSV, now {INPUT_CSV}).",
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    # (#31 Phase 5) --input-csv: run_pipeline passes its --input-csv here, so the
    # stats stage's CSV is the one extracted (it used to reach the stats stage only).
    input_csv = _parse_args(argv).input_csv or INPUT_CSV

    # 1. (#50) No external-binary check: the extractor is vendored in alto_tools.py
    #    and ships inside the image, so it can no longer be missing from PATH.

    _logger = ParadataLogger(
        program="ocr-postprocess",
        config={
            "script": "extract_ALTO_2_TXT",
            "method": "alto-tools",
            "n_workers": MAX_WORKERS,
        },
        paradata_dir=document_hook.stage_paradata_dir(),
        output_types=["txt"],
        config_dir=str(Path(__file__).resolve().parent / "setup"),
    )
    # alto_tools and FastText are "always" components in setup/para_config.txt, so the
    # paradata list them with their terms (Apache-2.0, CC BY-NC 4.0) without an
    # explicit log_component call for the alto-tools method.
    # The reading order shaped the text: a parameter, under the service's key and value (/process).
    _logger.set_parameter("reading_order", "alto")
    _total_inputs = 0

    # (#2) Always finalize, and record per-file successes/skips. The page list is read inside the
    # try, so a missing or empty one fails the paradata too (D13).
    try:
        # 2. Parse and Process
        try:
            df = document_hook.read_page_index(input_csv)  # (#31 Phase 5) `0001` stays `0001`
        except FileNotFoundError:
            print(f"CRITICAL ERROR: Could not find input file {input_csv}")
            _logger.fail(f"the page statistics CSV {os.path.basename(input_csv)} was not found")
            return 1

        print(f"Loaded {len(df)} pages to extract.")

        tasks = []
        for _, row in df.iterrows():
            tasks.append((row["file"], row["page"], row["path"], OUTPUT_TEXT_DIR))

        if not tasks:
            return document_hook.no_pages_to_extract(_logger, input_csv)
        _total_inputs = len(tasks)

        _doc_cfg = configparser.ConfigParser()
        _doc_cfg.read(CONFIG_PATH, encoding="utf-8")
        _document_json_dir = document_hook.resolve_document_json_dir(_doc_cfg.get("DOCUMENT", "JSON_DIR", fallback=""))

        print(f"Extracting with {MAX_WORKERS} workers...")
        with concurrent.futures.ProcessPoolExecutor(max_workers=MAX_WORKERS) as executor:
            results = list(tqdm(executor.map(extract_single_page, tasks), total=len(tasks)))

        if results:
            print(f"Extraction complete. Success rate: {sum(results) / len(results):.2%}")

        skips = document_hook.StageSkips(_logger)  # D13: a failed page fails the stage
        failed_docs = set()
        for t, r in zip(tasks, results, strict=True):
            if r:
                _logger.log_success("txt")
            else:
                skips.skip(t[2], "alto-tools extraction failed")
                failed_docs.add(str(t[0]))
                # Nothing partial (D13): no text of this page from an earlier run, no record of its document.
                Path(document_hook.page_text_file(OUTPUT_TEXT_DIR, t[0], t[1])).unlink(missing_ok=True)
        done = [t for t, r in zip(tasks, results, strict=True) if r]
        document_hook.name_files(
            _logger,
            [input_csv, *(t[2] for t in done)],
            [document_hook.page_text_file(OUTPUT_TEXT_DIR, t[0], t[1]) for t in done],
        )

        # (atrium-llm-enrich#13) pages[].ocr + content are field-/block-owned here;
        # read the just-written .txt files back per document rather than keeping
        # text in memory across the process pool boundary.
        # The engine is the producer's paradata (record schema 2.0 has no `pages[].ocr`, D9).
        _logger.set_parameter("ocr_engine", "alto-tools")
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
        print("Done.")
        status = skips.exit_status(_total_inputs)
    except BaseException as exc:  # a crash fails the stage's paradata too (D13)
        document_hook.stage_crashed(_logger, exc)
        raise
    finally:
        _logger.finalize(input_total=_total_inputs)
    return status


if __name__ == "__main__":
    sys.exit(main())
