#!/usr/bin/env python3
"""
text_stats_create.py — Step 2 of the text-lines method (#31): page statistics CSV.

Scans the per-page text files text_split.py wrote (`<dir>/<doc_id>/<doc_id>-<n>.txt`,
the root of `<dir>` and one level of subdirectories, like alto_stats_create.py and
json_stats_create.py) and writes the same 7-column page CSV those two produce:

    file, page, textlines, illustrations, graphics, strings, path

so extract_TEXT_2_TXT.py, classify_TEXT.py and aggregate_STAT.py consume it unchanged.
`textlines` counts non-blank lines, `strings` whitespace-separated tokens, and
`illustrations` the image objects text_split recorded per PDF page (pages_report.csv);
`graphics` has no text-format equivalent and is 0.

Hyphen-safe ids: `file` is the parent directory's name whenever the file is named
`<parent>-<digits>.txt` — the layout text_split writes — so a document called
`my-doc.pdf` stays `my-doc` (the ALTO/JSON stats scripts split on every "-" and would
report file `my`, page `doc`). Other names fall back to the LAST "-".
Hand-written page text files work too (`--skip-split`), in any encoding: the extract
stage decodes them (with [TEXT_INGEST].FALLBACK_ENCODINGS, as this stage counts them).

A page file that cannot be used — no numeric page suffix (classify_TEXT could not address
it), unreadable, or in a folder that cannot be listed — fails the stage (D13): its document
gets no rows at all, the other documents' rows are written, the paradata say `failed` and
the exit status is 1. A damaged pages_report.csv costs only the illustration counts (0,
with a warning).

Usage:
    python text_stats_create.py <input_folder> [-o <output_csv>]
"""

from __future__ import annotations

import argparse
import configparser
import csv
import os
import sys
from typing import Dict, List, Optional, Sequence, Tuple

import document_hook
from atrium_paradata import ParadataLogger
from page_split import doc_page_from_path
from text_formats import IngestError, ReaderOptions, decode_bytes, load_settings

CONFIG_PATH = os.getenv("LANGID_CONFIG", os.path.join("setup", "config.txt"))
COLUMNS = ["file", "page", "textlines", "illustrations", "graphics", "strings", "path"]
PAGES_REPORT = "pages_report.csv"


def file_page_from_path(path: str) -> Tuple[str, str]:
    """(file, page) for one page text file; page is "" when there is no numeric suffix.
    The split stages' one derivation (page_split.doc_page_from_path), digits only."""
    return doc_page_from_path(path, numeric=True)


class PagesReportError(RuntimeError):
    """text_split's pages_report.csv is there but cannot be read: the stage fails (D13)."""


def _page_images(folder: str) -> Dict[Tuple[str, str], int]:
    """{(file, page): images} from text_split's pages_report.csv, when present.

    A report that cannot be read fails the stage (D13, atrium-project#84) rather than counting every
    page's illustrations as 0."""
    path = os.path.join(folder, PAGES_REPORT)
    out: Dict[Tuple[str, str], int] = {}
    if not os.path.isfile(path):
        return out
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                try:
                    out[(row["file"], str(row["page"]))] = int(row.get("images") or 0)
                except (KeyError, ValueError):
                    continue
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise PagesReportError(f"cannot read {path}: {type(exc).__name__}: {exc}") from exc
    return out


def _process_single_txt(
    path: str, images: Dict[Tuple[str, str], int], fallbacks: Sequence[str] = ReaderOptions.fallback_encodings
) -> Tuple[Optional[Dict], Optional[str]]:
    """(row, None) for a usable page file, (None, reason) otherwise."""
    file_id, page = file_page_from_path(path)
    if not page:
        return None, "no numeric page suffix (expected <doc_id>-<n>.txt)"
    try:
        with open(path, "rb") as fh:
            text, _enc, _flags = decode_bytes(fh.read(), fallbacks)
    except (OSError, IngestError) as exc:
        return None, f"unreadable ({exc})"
    lines = text.splitlines()
    return (
        {
            "file": file_id,
            "page": int(page),
            "textlines": sum(1 for ln in lines if ln.strip()),
            "illustrations": images.get((file_id, page), 0),
            "graphics": 0,
            "strings": sum(len(ln.split()) for ln in lines),
            "path": path,
        },
        None,
    )


def _page_files(input_folder: str) -> Tuple[List[str], List[Tuple[str, str]]]:
    """(`*.txt` in the root and in each non-hidden immediate subdirectory, sorted;
    [(subdirectory, reason)] that could not be listed)."""
    found: List[str] = []
    skipped: List[Tuple[str, str]] = []
    with os.scandir(input_folder) as it:
        entries = sorted(it, key=lambda e: e.name)
    for entry in entries:
        if entry.name.startswith("."):
            continue  # hidden files and text_split's .tmp-/.old-<doc> directories
        if entry.is_file() and entry.name.lower().endswith(".txt"):
            found.append(entry.path)
        elif entry.is_dir(follow_symlinks=False):
            try:
                with os.scandir(entry.path) as sub:
                    for f in sorted(sub, key=lambda e: e.name):
                        if f.is_file() and not f.name.startswith(".") and f.name.lower().endswith(".txt"):
                            found.append(f.path)
            except OSError as exc:
                skipped.append((entry.path, f"unreadable directory ({exc})"))
    return found, skipped


def document_of(path: str, input_folder: str) -> str:
    """The document a skipped path belongs to: a document folder below the root (text_split's
    `<doc_id>/`) or a page file in one, else the id of a page file in the root."""
    path = os.path.abspath(path)
    if os.path.dirname(path) != os.path.abspath(input_folder):
        return os.path.basename(os.path.dirname(path))
    return os.path.basename(path) if os.path.isdir(path) else file_page_from_path(path)[0]


def process_text_files(
    input_folder: str, fallbacks: Sequence[str] = ReaderOptions.fallback_encodings
) -> Tuple[List[Dict], List[Tuple[str, str]]]:
    """(rows sorted by file then page, [(path, reason)] skipped)."""
    images = _page_images(input_folder)
    rows = []
    paths, skipped = _page_files(input_folder)
    for path in paths:
        row, reason = _process_single_txt(path, images, fallbacks)
        if row is None:
            skipped.append((path, reason))
        else:
            rows.append(row)
    rows.sort(key=lambda r: (r["file"], r["page"]))
    return rows, skipped


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Step 2 of the text-lines method (#31): build the page statistics CSV "
        "(file,page,textlines,illustrations,graphics,strings,path) from per-page text files.",
    )
    parser.add_argument(
        "input_folder", help="Directory holding <doc_id>/<doc_id>-<n>.txt page files (text_split output)."
    )
    parser.add_argument("-o", "--output", default="text_stats.csv", help="Output CSV path (default: text_stats.csv).")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.input_folder):
        print(f"Error: input folder not found: {args.input_folder}", file=sys.stderr)
        return 1
    cfg = configparser.ConfigParser(inline_comment_prefixes=None)
    cfg.read(CONFIG_PATH, encoding="utf-8")
    try:
        _limits, options = load_settings(cfg)
    except ValueError as exc:
        print(f"Error: invalid configuration in {CONFIG_PATH}: {exc}", file=sys.stderr)
        return 2

    logger = ParadataLogger(
        program="ocr-postprocess",
        # Settings only (atrium-project#84 decision 1): the pages read and the CSV written are entries.
        config={"script": "text_stats_create"},
        paradata_dir=document_hook.stage_paradata_dir(),
        output_types=["csv"],
        config_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "setup"),
    )
    rows: List[Dict] = []
    skipped: List[Tuple[str, str]] = []
    total = 0
    skips = document_hook.StageSkips(logger)  # D13: a page file that fails fails the stage
    try:
        try:
            rows, skipped = process_text_files(args.input_folder, options.fallback_encodings)
        except OSError as exc:
            print(f"Error: cannot list {args.input_folder}: {exc}", file=sys.stderr)
            logger.fail(f"cannot list the input folder: {exc}")
            return 1
        except PagesReportError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            logger.fail(str(exc))
            return 1
        total = len(rows) + len(skipped)
        failed_docs = {document_of(path, args.input_folder) for path, _reason in skipped}
        rows = [row for row in rows if row["file"] not in failed_docs]  # nothing partial for a document
        for path, reason in skipped:
            skips.skip(path, reason)
            print(f"  failed {path}: {reason}", file=sys.stderr)
        try:
            out_dir = os.path.dirname(os.path.abspath(args.output))
            os.makedirs(out_dir, exist_ok=True)
            with open(args.output, "w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            print(f"Error: cannot write {args.output}: {exc}", file=sys.stderr)
            logger.fail(f"cannot write the statistics CSV: {exc}")
            return 1
        logger.add_input_files(*(row["path"] for row in rows))
        logger.add_output_files(args.output)
        logger.log_success("csv", count=len(rows))
        print(f"Wrote {len(rows)} page rows to {args.output} ({len(skipped)} file(s) failed).")
        status = skips.exit_status(total)
    except BaseException as exc:  # a crash fails the stage's paradata too (D13)
        document_hook.stage_crashed(logger, exc)
        raise
    finally:
        logger.finalize(input_total=total, processed_total=len(rows))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
