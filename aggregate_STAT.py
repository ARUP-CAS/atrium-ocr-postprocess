#!/usr/bin/env python3
"""
aggregate_STAT.py

Step 4.2: Aggregate raw lines into page statistics.

Reads a directory of per-document CSVs produced by the classification step
and compiles final page-level stats, including:
  - Counts of each line category (Clear / Noisy / Trash / Non-text / Empty)
  - 'total_word_count'  - Sum of words in valid text lines
  - 'total_char_count'  - Sum of characters in valid text lines
  - 'avg_quality_score' - Mean composite quality score for relevant lines
  - 'avg_word_weird'    - Mean per-word weirdness ratio for relevant lines
  - 'avg_lang_score'    - Mean FastText confidence score
  - 'avg_perplex'       - Mean perplexity score
  - 'main_lang'         - The statistical mode (most frequent) language per page.
  - 'avg_vowel_ratio'   - Mean vowel ratio
  - 'ch_ratio'          - The ratio of caps_header lines to valid lines
  - (#8) 'clear_ratio', 'noisy_ratio', 'trash_ratio', 'non-text_ratio' - each category's share of
    the lines that are not Empty; 'empty_ratio' - Empty's share of all lines (RATIO_COLUMNS)

This process is parallelized using concurrent.futures.

(#3) The per-document line CSVs now carry additional columns for transparency
(`original_text`, `original_lang`, `orig_lang_score`, `weird_wx`) alongside the nine
diagnostic boolean columns after `caps_header` (six categoriser-rule flags + three
post-pass flags). This aggregation reads strictly by column name, safely ignoring
the new fields — page stats are unchanged — but a future revision could emit
per-page rule-frequency sums from them.

(D13, atrium-project#84) A CSV that cannot be read whole — a malformed row included, which
used to be dropped in silence (`on_bad_lines="skip"`) — or that holds no rows fails the
stage, named: its document gets no page stats and no record, the others are aggregated,
the paradata say `failed` and the exit status is 1. No CSV to aggregate exits 1 too.
"""

import argparse
import configparser
import multiprocessing
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
from tqdm import tqdm

import document_hook
from atrium_paradata import ParadataLogger

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# STANDARD_COLS = ["Clear", "Noisy", "Trash", "Non-text", "Empty"]
DEFAULT_CONFIG = "setup/config.txt"

#: (#8) Each category's share of the page, named `<category in lower case>_ratio` like the table's other
#: ratios. The four text categories are shares of the lines that are not `Empty` (`num_lines - Empty`);
#: `empty_ratio` is a share of all lines.
RATIO_COLUMNS = {
    "clear_ratio": "Clear",
    "noisy_ratio": "Noisy",
    "trash_ratio": "Trash",
    "non-text_ratio": "Non-text",
}
EMPTY_RATIO = "empty_ratio"

#: The page-statistics columns, in order: both paths of `_sum_metrics` write exactly these.
PAGE_STATS_COLUMNS = [
    "file",
    "page_num",
    "num_lines",
    "Clear",
    "Noisy",
    "Trash",
    "Non-text",
    "Empty",
    *RATIO_COLUMNS,
    EMPTY_RATIO,
    "total_word_count",
    "total_char_count",
    "avg_quality_score",
    "avg_word_weird",
    "avg_lang_score",
    "avg_perplex",
    "avg_vowel_ratio",
    "avg_rot_ratio",
    "ch_ratio",
    "main_lang",
]


def load_config(config_path):
    """Loads configuration fields mapped to required system paths.

    (#14) Defaults are aligned with the documented artifact names
    (DOC_LINE_CATEG / DOC_LINE_STATS) and the shipped config so a missing
    config file does not silently introduce a different directory layout.
    """
    config = configparser.ConfigParser()
    if not Path(config_path).exists():
        print(f"Warning: Configuration file {config_path} not found. Using defaults.")
        return {
            "input_dir": "data_samples/DOC_LINE_CATEG",
            "output_dir": "data_samples/DOC_LINE_STATS",
            "output_stats": "samples_page_stats.csv",
            "standard_cols": "Clear,Noisy,Trash,Non-text,Empty",
        }
    config.read(config_path, encoding="utf-8")

    # (#7 Phase 0) STANDARD_COLS was documented in [AGGREGATE] but never read:
    # main() called .get("standard_cols", ...) on a dict that lacked the key,
    # so the fallback default always won. Now wired through load_config().
    return {
        "input_dir": config.get("AGGREGATE", "RAW_LINES_CSV", fallback="data_samples/DOC_LINE_CATEG"),
        "output_dir": config.get("AGGREGATE", "OUTPUT_DOC_DIR", fallback="data_samples/DOC_LINE_STATS"),
        "output_stats": config.get("AGGREGATE", "OUTPUT_STATS", fallback="samples_page_stats.csv"),
        "standard_cols": config.get("AGGREGATE", "STANDARD_COLS", fallback="Clear,Noisy,Trash,Non-text,Empty"),
    }


def _add_category_ratios(page_df):
    """(#8) Each category's share of the page, as decimal fractions rounded to 4 places.

    `clear_ratio`, `noisy_ratio`, `trash_ratio` and `non-text_ratio` divide by the lines that are not
    `Empty`; `empty_ratio` divides by all lines. A zero denominator leaves the ratio undefined (NaN, an
    empty cell in the CSV), never infinite: a page of `Empty` lines only has `empty_ratio` 1.0 and the
    other four empty, and a page with no counted line has all five empty.
    """
    total = page_df["num_lines"].astype(float)
    text = total - page_df["Empty"].astype(float)
    for column, category in RATIO_COLUMNS.items():
        page_df[column] = (page_df[category].astype(float) / text.where(text > 0)).round(4)
    page_df[EMPTY_RATIO] = (page_df["Empty"].astype(float) / total.where(total > 0)).round(4)
    return page_df


def _sum_metrics(df, STANDARD_COLS):
    """Groups line data by page and aggregates the statistics."""
    if df.empty:
        return pd.DataFrame()

    valid_lines = df[df["categ"].isin(["Clear", "Noisy"])].copy()

    cat_counts = df.groupby(["file", "page_num", "categ"]).size().unstack(fill_value=0).reset_index()
    for col in STANDARD_COLS:
        if col not in cat_counts.columns:
            cat_counts[col] = 0

    if valid_lines.empty:
        stats = df[["file", "page_num"]].drop_duplicates().copy()
        for col in ["total_word_count", "total_char_count"]:
            stats[col] = 0
        for col in [
            "avg_quality_score",
            "avg_word_weird",
            "avg_lang_score",
            "avg_perplex",
            "avg_vowel_ratio",
            "avg_rot_ratio",
            "ch_ratio",
        ]:
            stats[col] = float("nan")
        stats["main_lang"] = "None"

        final_page_df = pd.merge(cat_counts, stats, on=["file", "page_num"], how="left")
        final_page_df["num_lines"] = final_page_df[STANDARD_COLS].sum(axis=1)
        return _add_category_ratios(final_page_df)[PAGE_STATS_COLUMNS]

    if "caps_header" in valid_lines.columns:
        valid_lines["caps_header"] = (
            valid_lines["caps_header"].map({"True": 1.0, "False": 0.0, True: 1.0, False: 0.0}).astype(float)
        )

    stats = (
        valid_lines.groupby(["file", "page_num"])
        .agg(
            total_word_count=("word_count", "sum"),
            total_char_count=("char_count", "sum"),
            avg_quality_score=("quality_score", "mean"),
            avg_word_weird=("word_weird", "mean"),
            avg_lang_score=("lang_score", "mean"),
            avg_perplex=("perplex", "mean"),
            # avg_symbol=('symbol', 'mean'),
            avg_vowel_ratio=("vowel_ratio", "mean"),
            avg_rot_ratio=("rot_ratio", "mean"),
        )
        .reset_index()
    )

    if "caps_header" in valid_lines.columns:
        ch_stats = valid_lines.groupby(["file", "page_num"])["caps_header"].mean().reset_index(name="ch_ratio")
        stats = pd.merge(stats, ch_stats, on=["file", "page_num"], how="left")
    else:
        stats["ch_ratio"] = 0.0

    if "lang" in valid_lines.columns:

        def mode_lang(x):
            return x.mode().iloc[0] if not x.empty else "None"

        lang_stats = valid_lines.groupby(["file", "page_num"])["lang"].apply(mode_lang).reset_index(name="main_lang")
        stats = pd.merge(stats, lang_stats, on=["file", "page_num"], how="left")
    else:
        stats["main_lang"] = "None"

    final_page_df = pd.merge(cat_counts, stats, on=["file", "page_num"], how="left")

    for count_col in ["total_word_count", "total_char_count", "word_count", "char_count"]:
        if count_col in final_page_df.columns:
            final_page_df[count_col] = final_page_df[count_col].fillna(0).astype(int)

    final_page_df["num_lines"] = final_page_df[STANDARD_COLS].sum(axis=1)
    return _add_category_ratios(final_page_df)[PAGE_STATS_COLUMNS]


def _page_records_from_stats(page_stats_df) -> list:
    """Project one document's aggregated page-stats row onto atrium_document's
    `pages[]` shape: quality_score (this stage's own avg_quality_score) plus
    quality_band, reduced from the same Clear/Noisy/Trash counts already computed
    by _sum_metrics — the schema's three-way enum is exactly this repo's own
    category vocabulary, so the reduction has nothing to invent.

    `quality_band` is omitted when none of the three is counted (an all-`Empty` /
    all-`Non-text` page), as `service/text_api._page_records_from_lines` omits it:
    the vote's tie-break favours "Clear", so counting zeros would call a page with
    no text on it pristine. On the 307 collections that is 48,544 of 1,226,349
    pages (ocr-postprocess#3, stage 17).
    """
    records = []
    for _, row in page_stats_df.iterrows():
        rec = {"page": str(row["page_num"])}
        clear, noisy, trash = int(row.get("Clear", 0)), int(row.get("Noisy", 0)), int(row.get("Trash", 0))
        if clear or noisy or trash:
            rec["quality_band"] = document_hook.quality_band(clear, noisy, trash)
        qs = row.get("avg_quality_score")
        if pd.notna(qs):
            # 4 decimals, as record_scoring writes it for /process and /score_record (atrium-project#72).
            rec["quality_score"] = round(float(qs), 4)
        records.append(rec)
    return records


def _natural_file_key(file_id) -> tuple:
    """Sort key for document ids: all-digit ids in numeric order (as when pandas read
    them as integers), every other id in code-point order after them."""
    text = str(file_id)
    return (0, int(text), text) if text.isascii() and text.isdigit() else (1, 0, text)


def sort_page_stats(df: "pd.DataFrame") -> "pd.DataFrame":
    """The final page-stats order: by file (natural order), then page.

    (#31 Phase 4) `file` is read as text now, so `0001` stays `0001` — sorting that
    column as plain strings would reorder all-numeric ALTO ids ("10" < "9"), and ids
    of mixed type used to make sort_values raise. Mapping each id to its rank in
    natural order keeps every existing order byte-identical: numeric ids numerically,
    CTX… ids by code point.
    """
    if "file" not in df.columns or "page_num" not in df.columns:
        return df
    rank = {v: i for i, v in enumerate(sorted(df["file"].astype(str).unique(), key=_natural_file_key))}
    return df.sort_values(
        by=["file", "page_num"], key=lambda col: col.astype(str).map(rank) if col.name == "file" else col
    )


def process_csv_file(file_path, STANDARD_COLS):
    """Reads a single CSV file and returns aggregated page metrics."""
    try:
        dtype_map = {
            # (#31 Phase 4) a document id is text: `0001` must not become 1.
            "file": str,
            "split_ws": str,
            "split_we": str,
            "word_count": "float64",
            "char_count": "float64",
            "quality_score": "float64",
            "word_weird": "float64",
            "lang_score": "float64",
            "perplex": "float64",
            "garbage_density": "float64",
            # 'symbol': 'float64',
            "vowel_ratio": "float64",
            "rot_ratio": "float64",
        }

        # A malformed row fails the file (D13): "skip" dropped it, and its line, in silence.
        df = pd.read_csv(file_path, dtype=dtype_map, on_bad_lines="error")

        if df.empty:
            return None

        df.columns = df.columns.str.strip()
        if "file" in df.columns:
            # One CSV per document (classify writes <file_id>.csv): an id pandas still
            # reads as missing (`NA`, `null`) is this file's own.
            df["file"] = df["file"].fillna(Path(file_path).stem)

        return _sum_metrics(df, STANDARD_COLS)

    except pd.errors.EmptyDataError:
        return None
    except Exception as exc:
        return exc


def main(argv=None):
    parser = argparse.ArgumentParser(description="Aggregate post-classification line metrics into page stats.")
    parser.add_argument("--config", type=str, default=DEFAULT_CONFIG, help="Path to config file.")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    input_dir = Path(config["input_dir"])
    output_dir = Path(config["output_dir"])
    output_stats_path = Path(config["output_stats"])
    STANDARD_COLS = frozenset(config.get("standard_cols", "Clear,Noisy,Trash,Non-text,Empty").split(","))

    if not input_dir.exists():
        print(f"Error: Input directory {input_dir} does not exist.")
        sys.exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)
    output_stats_path.parent.mkdir(parents=True, exist_ok=True)

    csv_files = list(input_dir.glob("*.csv"))
    if not csv_files:
        # Nothing to aggregate is not a result (D13): the pipeline stops here (it used to exit 0).
        print(f"Error: no CSV files found in {input_dir}.")
        sys.exit(1)

    # With this:
    from document_hook import PROGRAM_NAME

    logger = ParadataLogger(
        program=PROGRAM_NAME,
        # Settings only (atrium-project#84 decision 1): the config file, the CSVs read and the stats
        # written are entries by file name and SHA-512.
        config={"standard_cols": sorted(STANDARD_COLS)},
        paradata_dir=document_hook.stage_paradata_dir(),
        output_types=["csv"],
        config_dir=str(Path(__file__).resolve().parent / "setup"),
    )

    _doc_cfg = configparser.ConfigParser()
    _doc_cfg.read(args.config, encoding="utf-8")
    document_json_dir = document_hook.resolve_document_json_dir(_doc_cfg.get("DOCUMENT", "JSON_DIR", fallback=""))

    logger.add_input_files(args.config, *sorted(csv_files))
    print(f"Aggregating {len(csv_files)} documents using Multiprocessing...")
    all_page_stats = []

    max_cores = min(multiprocessing.cpu_count(), 12)
    skips = document_hook.StageSkips(logger)  # D13: a CSV that fails fails the stage, named

    try:
        with ProcessPoolExecutor(max_workers=max_cores) as executor:
            # futures = {executor.submit(process_csv_file, f): f for f in csv_files}
            futures = {executor.submit(process_csv_file, f, STANDARD_COLS): f for f in csv_files}

            for future in tqdm(as_completed(futures), total=len(csv_files), desc="Aggregating Page Stats"):
                original_file = futures[future]

                try:
                    result = future.result()
                    if isinstance(result, Exception):
                        tqdm.write(f"Error processing file {original_file.name}: {result}")
                        skips.skip(original_file.name, f"Processing Error: {result}")
                    elif result is not None and not result.empty:
                        # (atrium-llm-enrich#13) pages[] is field-owned here: quality_score/
                        # quality_band only — page-classification's category/
                        # category_confidence and nlp-enrich's teitok_surface pass through
                        # untouched via merge_block. The record first: a document whose record
                        # fails gets no page stats either (D13).
                        document_hook.write_document_block(
                            document_json_dir,
                            original_file.stem,
                            merge_blocks={"pages": _page_records_from_stats(result)},
                            logger=logger,
                        )
                        all_page_stats.append(result)
                        doc_out = output_dir / f"stats_{original_file.stem}.csv"
                        result.to_csv(doc_out, index=False, encoding="utf-8")
                        logger.add_output_files(doc_out)
                        logger.log_success("csv")
                    else:
                        skips.skip(original_file.name, "Empty or invalid CSV structure")
                except Exception as exc:
                    tqdm.write(f"Hard crash while processing {original_file.name}: {exc}")
                    skips.skip(original_file.name, f"Hard Crash: {exc}")

        if all_page_stats:
            print("Consolidating final page stats ...")
            final_df = pd.concat(all_page_stats, ignore_index=True)

            final_df = sort_page_stats(final_df)

            final_df.to_csv(output_stats_path, index=False, encoding="utf-8")
            logger.add_output_files(output_stats_path)
            print(f"Done. Final stats saved to {output_stats_path}")
        else:
            print("No valid page stats could be aggregated.")
        status = skips.exit_status(len(csv_files))

    except BaseException as exc:  # a crash fails the stage's paradata too (D13)
        document_hook.stage_crashed(logger, exc)
        raise
    finally:
        logger.finalize(input_total=len(csv_files))
    return status


if __name__ == "__main__":
    sys.exit(main())
