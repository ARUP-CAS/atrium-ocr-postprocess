#!/usr/bin/env python3
"""
extract_TEXT_2_TXT.py — Step 3 of the text-lines method (#31): classify-ready page text.

The 5th extraction method (`run_pipeline.py --method text-lines`), CSV-driven like the
ALTO and JSON extractors: it reads the page statistics CSV (`file,page,path`, built by
text_stats_create.py from text_split.py's output) and writes, per page,

    <OUTPUT_TXT_TEXT>/<file>/<file>-<page>.txt     what classify_TEXT.py reads

after the one policy the categorizer needs (text_formats.shape_lines): lines are
normalized (NFC, control/zero-width characters removed, soft hyphens resolved), blank
lines dropped unless [TEXT_INGEST].KEEP_BLANK_LINES, and any line longer than
[TEXT_INGEST].MAX_LINE_CHARS wrapped at a word boundary — a single 30,000-character
paragraph would otherwise pad a whole perplexity batch to the model's full context.

It also writes one **line table** per document,

    <OUTPUT_LINES_TEXT>/<file>.csv     file,page_num,line_num,text,page_label

— "the ordered text lines of the input as CSV rows", before any categorization. It is
built from the very list written to the page file, so its (page_num, line_num) are the
numbers classify_TEXT.py will assign to the same lines (it enumerates `readlines()`
from 1 per page); the columns are the key columns of DOC_LINE_CATEG, so nlp-enrich and
llm-enrich can read it too. Page files in any encoding are accepted (hand-made input
with --skip-split): each is decoded through text_formats.decode_bytes.

With [DOCUMENT].JSON_DIR set, pages/content are accreted into `<file>.document.json`
exactly like the other extractors (engine "text-lines"); for a born-digital record the
document_hook guard keeps them out (see docs/text_inputs.md).

A page, a line table or a document record that fails fails the stage (D13,
atrium-project#84): the document gets no line table and no record (a failed page's
text from an earlier run is removed), the other documents are still written, the
paradata say `failed` and the exit status is 1. An unreadable statistics CSV or a bad
configuration stops the stage before anything is written (1 / 2).

Usage:
    python extract_TEXT_2_TXT.py [--input-csv CSV] [--output-dir DIR] [--lines-dir DIR]
"""

from __future__ import annotations

import argparse
import configparser
import csv
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import document_hook
import text_formats
from atrium_paradata import ParadataLogger

CONFIG_PATH = os.getenv("LANGID_CONFIG", "setup/config.txt")
LINE_TABLE_COLUMNS = ["file", "page_num", "line_num", "text", "page_label"]
DEFAULT_OUTPUT_DIR = "./data_samples/PAGE_TXT_TEXT"
DEFAULT_LINES_DIR = "./data_samples/DOC_LINES_TEXT"


def _parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Step 3 of the text-lines method (#31): write classify-ready page text and a per-document "
        "line table (file,page_num,line_num,text,page_label) from the page statistics CSV."
    )
    parser.add_argument(
        "--input-csv", default=None, help="Page statistics CSV (default: [EXTRACT].INPUT_CSV_TEXT, else INPUT_CSV)."
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help=f"Page text output dir (default: [EXTRACT].OUTPUT_TXT_TEXT, {DEFAULT_OUTPUT_DIR}).",
    )
    parser.add_argument(
        "--lines-dir",
        default=None,
        help=f"Line table output dir (default: [EXTRACT].OUTPUT_LINES_TEXT, {DEFAULT_LINES_DIR}).",
    )
    return parser.parse_args(argv)


def _same_dir(a: str, b: str) -> bool:
    return bool(a and b) and os.path.abspath(a) == os.path.abspath(b)


def read_page_lines(path: str, fallbacks) -> List[str]:
    """Decoded, newline-normalized lines of one page text file (form feeds become breaks)."""
    with open(path, "rb") as fh:
        data = fh.read()
    if not data:
        return []
    text, _enc, _flags = text_formats.decode_bytes(data, fallbacks)
    text = text_formats.normalize_newlines(text).replace("\f", "\n")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


class PagesReportError(RuntimeError):
    """text_split's pages_report.csv is there but cannot be read: the stage fails (D13)."""


def _page_labels(page_csv_dir: str) -> Dict[Tuple[str, str], str]:
    """{(file, page): original label} from text_split's pages_report.csv, if it is there.

    No report: the page numbers are the labels. A report that cannot be read fails the stage
    (D13, atrium-project#84): the line tables would otherwise carry page numbers where the
    document has labels, and the record would key its pages by them.
    """
    path = os.path.join(page_csv_dir, "pages_report.csv")
    labels: Dict[Tuple[str, str], str] = {}
    if not os.path.isfile(path):
        return labels
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                labels[(row.get("file", ""), str(row.get("page", "")))] = row.get("page_label", "")
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise PagesReportError(f"cannot read {path}: {type(exc).__name__}: {exc}") from exc
    return labels


class _LabelIndex:
    """Page labels looked up per page directory — the pages_report.csv next to each
    document's own `<doc>/` folder, read once. (One report for all tasks, taken from
    the first task's folder, mislabelled every other input directory.)"""

    def __init__(self):
        self._by_dir: Dict[str, Dict[Tuple[str, str], str]] = {}

    def get(self, file_id: str, page: int, path: str) -> str:
        report_dir = str(Path(path).parent.parent)
        if report_dir not in self._by_dir:
            self._by_dir[report_dir] = _page_labels(report_dir)
        return self._by_dir[report_dir].get((file_id, str(page)), str(page))


def main(argv: Optional[list] = None) -> int:
    args = _parse_args(argv)
    cfg = configparser.ConfigParser(inline_comment_prefixes=None)
    cfg.read(CONFIG_PATH, encoding="utf-8")
    try:
        _limits, options = text_formats.load_settings(cfg)
    except ValueError as exc:
        print(f"CRITICAL ERROR: invalid configuration in {CONFIG_PATH}: {exc}", file=sys.stderr)
        return 2

    # (#31 Phase 5) text-lines' own stats CSV first ([EXTRACT].INPUT_CSV_TEXT), as in run_pipeline.
    input_csv = (
        args.input_csv
        or cfg.get("EXTRACT", "INPUT_CSV_TEXT", fallback="").strip()
        or cfg.get("EXTRACT", "INPUT_CSV", fallback="./data_samples/test_alto_stats.csv")
    )
    output_dir = args.output_dir or cfg.get("EXTRACT", "OUTPUT_TXT_TEXT", fallback=DEFAULT_OUTPUT_DIR)
    lines_dir = args.lines_dir or cfg.get("EXTRACT", "OUTPUT_LINES_TEXT", fallback=DEFAULT_LINES_DIR)

    # classify_TEXT.py skips any document whose <OUTPUT_LINES_LOG>/<file>.csv already
    # exists (resume), and aggregate_STAT.py globs every *.csv there: a line table
    # written into that directory would make both treat it as categorized output.
    for section, key in (("CLASSIFY", "OUTPUT_LINES_LOG"), ("AGGREGATE", "RAW_LINES_CSV")):
        if _same_dir(lines_dir, cfg.get(section, key, fallback="")):
            print(
                f"CRITICAL ERROR: [EXTRACT].OUTPUT_LINES_TEXT ({lines_dir}) is the same directory as "
                f"[{section}].{key}; line tables there would be mistaken for categorized output.",
                file=sys.stderr,
            )
            return 2

    labels = _LabelIndex()
    _logger = ParadataLogger(
        program=document_hook.PROGRAM_NAME,
        config={
            "script": "extract_TEXT_2_TXT",
            "method": "text-lines",
            "max_line_chars": options.max_line_chars,
            "keep_blank_lines": options.keep_blank_lines,
        },
        paradata_dir=document_hook.stage_paradata_dir(),
        output_types=["txt", "csv"],
        config_dir=str(Path(__file__).resolve().parent / "setup"),
    )
    # No log_component(): stdlib + text_formats' pure-Python normalization only.

    doc_json_dir = document_hook.resolve_document_json_dir(cfg.get("DOCUMENT", "JSON_DIR", fallback=""))
    ok = 0
    skips = document_hook.StageSkips(_logger)  # D13: a failed page, line table or record fails the stage
    failed_docs: set = set()
    table_rows: Dict[str, List[Dict[str, object]]] = {}
    read: List[object] = [input_csv]
    written: List[object] = []
    tasks: List[Tuple[str, int, str]] = []
    bad_rows: List[Tuple[str, str, str]] = []
    csv_name = os.path.basename(str(input_csv))
    # The page list is read inside the try, so a missing, unreadable or empty one fails the paradata
    # too (D13).
    try:
        try:
            df = document_hook.read_page_index(input_csv)  # imports pandas lazily
        except FileNotFoundError:
            print(f"CRITICAL ERROR: Could not find input file {input_csv}", file=sys.stderr)
            _logger.fail(f"the page statistics CSV {csv_name} was not found")
            return 1
        except Exception as exc:  # a damaged or unreadable CSV (pandas ParserError, EmptyDataError, …)
            print(f"CRITICAL ERROR: cannot read {input_csv}: {type(exc).__name__}: {exc}", file=sys.stderr)
            _logger.fail(f"cannot read {csv_name}: {type(exc).__name__}: {exc}")
            return 1
        missing = {"file", "page", "path"} - set(df.columns)
        if missing:
            print(f"CRITICAL ERROR: {input_csv} lacks column(s) {', '.join(sorted(missing))}", file=sys.stderr)
            _logger.fail(f"{csv_name} lacks column(s) {', '.join(sorted(missing))}")
            return 1
        print(f"Loaded {len(df)} pages to extract.")
        if df.empty:
            return document_hook.no_pages_to_extract(_logger, input_csv)

        for number, (_, row) in enumerate(df.iterrows(), 2):  # line 1 is the header
            blank = [column for column, empty in row[["file", "page", "path"]].isna().items() if empty]
            file_id = "" if "file" in blank else str(row["file"])
            if blank:
                # A row without its file, page or path is a page that cannot be read: it fails, as
                # the others do (D13). It used to be dropped without a word.
                bad_rows.append((file_id, f"{csv_name} line {number}", f"no {', '.join(blank)} in the row"))
                continue
            try:
                page = int(row["page"])
            except (TypeError, ValueError):
                bad_rows.append((file_id, f"{row['file']}: page {row['page']!r}", "page number is not an integer"))
                continue
            tasks.append((file_id, page, str(row["path"])))

        for file_id, bad, reason in bad_rows:
            skips.skip(bad, f"text-lines extraction failed: {reason}")
            if file_id:
                failed_docs.add(file_id)
        for file_id, page, path in tasks:
            out_path = Path(output_dir) / file_id / f"{file_id}-{page}.txt"
            try:
                raw = read_page_lines(path, options.fallback_encodings)
                lines = text_formats.shape_lines(raw, options.max_line_chars, options.keep_blank_lines)
                while lines and not lines[-1]:
                    lines.pop()  # a trailing blank line is invisible to readlines(): keep the table in step
                out_path.parent.mkdir(parents=True, exist_ok=True)
                # No final newline, like the other extractors: document_hook joins pages
                # into content.text verbatim, and classify's readlines() does not need it.
                # Unchanged text keeps its file time, so classify's resume still skips it.
                document_hook.write_text_if_changed(out_path, "\n".join(lines), newline="\n")
            except (OSError, text_formats.IngestError) as exc:
                skips.skip(path, f"text-lines extraction failed: {exc}")
                failed_docs.add(file_id)
                out_path.unlink(missing_ok=True)  # an earlier run's text of this page is stale now
                print(f"  failed {path}: {exc}", file=sys.stderr)
                continue
            ok += 1
            read.append(path)
            written.append(out_path)
            _logger.log_success("txt")
            label = labels.get(file_id, page, path)
            rows = table_rows.setdefault(file_id, [])
            rows.extend(
                {"file": file_id, "page_num": page, "line_num": n, "text": text, "page_label": label}
                for n, text in enumerate(lines, 1)
            )

        os.makedirs(lines_dir, exist_ok=True)
        # The engine is the producer's paradata (record schema 2.0 has no `pages[].ocr`, D9).
        _logger.set_parameter("ocr_engine", "text-lines")
        for doc_id, page_ids in document_hook.group_tasks_by_doc(tasks).items():
            if doc_id in failed_docs:
                continue  # nothing partial (D13): a document with a failed page gets no line table and no record
            table = os.path.join(lines_dir, f"{doc_id}.csv")
            rows = sorted(table_rows.get(doc_id, []), key=lambda r: (r["page_num"], r["line_num"]))
            try:
                with open(table, "w", encoding="utf-8", newline="") as fh:
                    writer = csv.DictWriter(fh, fieldnames=LINE_TABLE_COLUMNS, lineterminator="\n")
                    writer.writeheader()
                    writer.writerows(rows)
            except OSError as exc:
                Path(table).unlink(missing_ok=True)  # nothing partial of it either
                skips.skip(doc_id, f"line table not written: {exc}")
                print(f"  line table for {doc_id} not written: {exc}", file=sys.stderr)
                continue
            try:
                pages, content = document_hook.pages_and_content_from_text(output_dir, doc_id, page_ids)
                document_hook.write_document_block(
                    doc_json_dir,
                    doc_id,
                    merge_blocks={"pages": pages} if pages else None,
                    set_blocks={"content": content} if pages else None,
                    logger=_logger,
                )
            except Exception as exc:  # a record that fails validation fails its document (and the stage)
                Path(table).unlink(missing_ok=True)  # and the document keeps no line table either
                skips.skip(doc_id, f"document record not written: {type(exc).__name__}: {exc}")
                print(f"  document record for {doc_id} not written: {type(exc).__name__}: {exc}", file=sys.stderr)
                continue
            written.append(table)
            _logger.log_success("csv")
        document_hook.name_files(_logger, read, written)
        total = len(tasks) + len(bad_rows)
        print(f"Extraction complete. Success rate: {ok / total:.2%}" if total else "Nothing extracted.")
        status = skips.exit_status(total)
    except PagesReportError as exc:  # the page labels cannot be read: nothing is labelled by guess (D13)
        print(f"CRITICAL ERROR: {exc}", file=sys.stderr)
        _logger.fail(str(exc))
        return 1
    except BaseException as exc:  # a crash fails the stage's paradata too (D13)
        document_hook.stage_crashed(_logger, exc)
        raise
    finally:
        _logger.finalize(input_total=len(tasks) + len(bad_rows), processed_total=ok)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
