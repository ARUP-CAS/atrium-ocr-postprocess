#!/usr/bin/env python3
"""
json_stats_create.py

Purpose:
This script scans a given input folder for JSON OCR-output files. It can scan
both the root of the folder and one level of subdirectories, mirroring
alto_stats_create.py's walk.

(#31) As of page_split.py's split_json_document(), a generic JSON document is
split into pages up front just like ALTO, so this script's input is
post-split, per-page JSON (`<file>-<page>.json`) — no different in shape from
what alto_stats_create.py already scans. Unlike ALTO XML, a generic JSON OCR
export has no external element-counting tool (there is no "alto-tools -s"
equivalent), so this produces one CSV row per JSON file: file/page derived
from the split filename (page_split.doc_page_from_path, shared with
alto_stats_create.py), textlines/illustrations/graphics=0 (no
structural equivalent exists for JSON), and strings=the number of text lines
extract_JSON_2_TXT.py will pull out of that file (its page_text_lines walk, so
the count matches what will actually be extracted).

This CSV has the same columns as the ALTO stats CSV (file, page, textlines,
illustrations, graphics, strings, path), so it's a drop-in input for the same
downstream stages (extract_JSON_2_TXT.py, classify_TEXT.py, aggregate_STAT.py)
without any changes to those scripts.

A page file that cannot be parsed fails the stage (D13): its document gets no rows at
all, the other documents' rows are written, the paradata say `failed` and the exit
status is 1.

Usage:
    python json_stats_create.py <input_folder> [-o <output_csv>]
"""

import argparse
import json
import os
import sys

import pandas as pd

import document_hook
from atrium_paradata import ParadataLogger
from extract_JSON_2_TXT import page_text_lines
from page_split import doc_page_from_path, page_sort_key, without_failed_documents


def _process_single_json(json_path, fname):
    """
    Process one JSON file: parse it and build the result record.

    Returns:
        (dict, None)  on success — the record dict and no skip reason.
        (None, str)   on failure — no record and a human-readable skip reason.
    """
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        return None, f"could not parse JSON: {e}"

    n_strings = len(page_text_lines(data))

    # --- (D7) Derive file ID and page ID from the split filename ---
    # e.g. "doc123/doc123-1.json" -> file="doc123", page="1" — same convention as
    # alto_stats_create._process_single_xml, since page_split.py names split JSON
    # pages identically to split ALTO pages. Both call page_split.doc_page_from_path()
    # (hub canonical_doc_id() for the suffix, the page directory for the doc_id, so a
    # hyphenated doc_id survives — #31 Phase 5).
    file_id, page = doc_page_from_path(json_path)

    rec = {
        "file": file_id,
        "page": page,
        "textlines": 0,
        "illustrations": 0,
        "graphics": 0,
        "strings": n_strings,
        "path": json_path,
    }
    return rec, None


def process_json_files(directory_path):
    """
    Processes all JSON files found directly within a given directory.

    Args:
        directory_path (str): The folder to scan for .json files.

    Returns:
        tuple[list[dict], int, list[tuple[str, str]]]:
            - list of per-file result dicts
            - total number of JSON files found
            - list of (json_path, reason) pairs that failed (skipped)
    """
    json_files = [
        (os.path.join(directory_path, fname), fname)
        for fname in os.listdir(directory_path)
        if fname.lower().endswith(".json")
    ]

    _total_inputs = len(json_files)
    results = []
    _skips = []

    for json_path, fname in json_files:
        rec, reason = _process_single_json(json_path, fname)
        if reason is not None:
            _skips.append((json_path, reason))
        else:
            results.append(rec)

    # (#31 Phase 5) rows in reading order: the extractors join a document's pages in CSV order.
    results.sort(key=lambda rec: (rec["file"], page_sort_key(rec["page"])))
    return results, _total_inputs, _skips


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("input_folder", help="Folder containing JSON OCR files or subfolders with them")
    parser.add_argument("-o", "--output", default="json_stats.csv", help="Output CSV file path")
    args = parser.parse_args(argv)

    _logger = ParadataLogger(
        program="ocr-postprocess",
        # Settings only (atrium-project#84 decision 1): the pages read and the CSV written are entries.
        config={"script": "json_stats_create"},
        paradata_dir=document_hook.stage_paradata_dir(),
        output_types=["csv"],
        config_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "setup"),
    )
    _total_inputs = 0
    _read: list = []
    _skips = document_hook.StageSkips(_logger)  # D13: a page file that fails fails the stage

    try:
        if os.path.exists(args.output):
            os.remove(args.output)
        # Inside the try: a folder that cannot be listed fails the stage's paradata too (D13).
        subdirs = [
            os.path.join(args.input_folder, d)
            for d in sorted(os.listdir(args.input_folder))
            if os.path.isdir(os.path.join(args.input_folder, d))
        ]
        first = True

        for scan_dir in [*subdirs, args.input_folder]:
            stats, doc_inputs, doc_skips = process_json_files(scan_dir)
            stats = without_failed_documents(stats, [sk_path for sk_path, _reason in doc_skips])
            _read.extend(rec["path"] for rec in stats)
            _total_inputs += doc_inputs
            _logger.log_success("csv", count=len(stats))
            for sk_path, reason in doc_skips:
                _skips.skip(sk_path, reason)

            if stats:
                df = pd.DataFrame(stats)
                if first:
                    df.to_csv(args.output, index=False, header=True)
                    first = False
                else:
                    df.to_csv(args.output, index=False, header=False, mode="a")
                print(f"Processed {len(stats)} files from {scan_dir}")

        _logger.add_input_files(*_read)
        if os.path.exists(args.output):
            _logger.add_output_files(args.output)
        print("Done.")
        status = _skips.exit_status(_total_inputs)
    except BaseException as exc:  # a crash fails the stage's paradata too (D13)
        document_hook.stage_crashed(_logger, exc)
        raise
    finally:
        _logger.finalize(input_total=_total_inputs)
    return status


if __name__ == "__main__":
    sys.exit(main())
