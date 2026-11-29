#!/usr/bin/env python3
"""
tools/decide_lines.py — the ambiguity selector for decision models (#10; ufal/atrium-project#83)
================================================================================================

Parked during the AMČR pilot: not part of the pipeline or the service.

Which lines would a decision model be asked about? This tool answers that without any model. It
reads ``DOC_LINE_CATEG`` CSVs (``--input``) or records 2.0 (``--records``), scores every line again with
the production scorer (``classify_TEXT.score_line``) inside ``text_util.rule_fire_capture()``, and tags
the lines the rule cascade is least sure of. A CSV carries the model-derived inputs (FastText's label,
the perplexity), so its rows are re-scored as the offline re-scorer does (``_rescore_row``); a record
carries none of them, so its lines are scored as the record builder scored them, with the service's
models, and the record's document passes are run again for their ``pp_*`` flags (``record_lines``):

====  =================================================================================================
Tag   Population
====  =================================================================================================
S1    at most 3 words (``ISOLATED_CHAR_MIN_TOKENS``), no Czech diacritics, stored ``Clear`` or ``Noisy``
S2    a late-gate red flag fired (9a–9f) but the per-line verdict is not ``Trash``: no conviction
S3    the score ``categorize_line`` received (before it is clamped into its band) within ``--margin``
      of ``CATEG_TRASH_SCORE_MAX`` (0.55), or ``valid_word_ratio`` within ``--margin`` of
      ``MOSTLY_READABLE_VALID_MIN`` (0.85)
S4    FastText's raw label is neither Czech nor Slovak, at ``orig_lang_score`` ≥ ``--foreign-min``
      (0.85), and the line is stored ``Noisy``
S5    a document pass changed the line (``pp_dedup``, ``pp_surrounded_trash``, ``pp_inverted_run``,
      ``pp_page_context``)
====  =================================================================================================

"Stored" is the category in the CSV or the record, the pipeline's final answer. The per-line verdict
is the re-score's, before any document pass. A line whose category after the passes differs from the
stored one is counted as ``drift``: the input was written by other code, constants or model numbers
than the ones this run uses. A record's line is keyed by its ``page`` and ``line``; a CSV's by
``file``, ``page_num`` and ``line_num``, which the batch path's records carry as the same key. A block
scored as one unit (``unit: "block"``) is not a line and is not asked.

With ``--gold`` (``tools/gold/sidecars/issue30_gold_2067.csv``) only the gold lines are read, and each
tag reports how the stored category compares with ``gold_categ``. That is the room a decision model
has to improve on the rules, measured before any model is called.

Nothing is changed: no rule, threshold, column, record or default (the pilot freeze). Output::

    <out-dir>/DOC_LINE_DECIDE_SELECT.csv   one row per tagged line (key, tags, categories, signals, text)
    <out-dir>/decide_lines_counts.json     the population of each tag, overlaps, drift, the gold view

Run it from the repository root::

    python3 tools/decide_lines.py --input data_samples/DOC_LINE_CATEG --out-dir /tmp/select
    python3 tools/decide_lines.py --input <DOC_LINE_CATEG dir on the cluster> \\
        --gold tools/gold/sidecars/issue30_gold_2067.csv --out-dir <dir> --workers 8

**The decision run (``--decide``, offline, shadow mode).** The model reads the text only: ``line``,
the two lines before and after it on the same page, and FastText's raw label; no rule signal is
sent. Every scored line (``--gold``: every gold line; ``--tags-only``: the S1–S5 lines;
``--sample-rate``: a reproducible share) is asked ``decisions/line_quality.v2.json``:

* ten yes/no *degradation factors* (``FACTORS``), each the reader's view of what a rule detector
  measures (``RULE_VIEW``): stray symbols, digits in words, repeated characters, too few vowels,
  invented letter strings, misplaced capitals, misread letters, split or merged words, letter
  shapes no word uses (what an upside-down or mirrored line gives), nearly every letter wrong (what
  handwriting read as print gives);
* ``f_foreign`` (another language than Czech or Slovak), context for S4, not a degradation;
* ``quality``, a ``score`` from 0 (garbage) to 4 (clean); ``quality`` in the table is its
  expectation / 4. ``damage_index`` is the mean probability of the ten factors, computed here as a
  check on the score.

**Text, never the page.** Every question is about what the OCR text shows. The page's orientation
and its script (printed, typed, handwritten) are its form, read from the image by
atrium-page-classification (its B4 orientation and B3 elements); the two symptom factors name a
pattern in the text and assert nothing about the page (ufal/atrium-project#83, "Form and content").

A line tagged S1–S5 is also asked ``decisions/line_category.v1.json``, the category choice
(``Clear``, ``Noisy``, ``Trash``, ``Non-text``), in the same request. Both sets follow
``decisions/question_set.schema.json``. The answers go to files of their own, one line per document
and set (``decisions/answers.schema.json``: the document by ``doc_id``, its lines by ``page`` and
``line``, the model's probabilities, no run data)::

    <out-dir>/line_quality.v2.line.answers.jsonl   every line asked
    <out-dir>/line_category.v1.line.answers.jsonl  the lines tagged S1–S5
    <out-dir>/DOC_LINE_DECIDE.csv                  the evaluation view: key, tags, categories, rule view,
                                                   the model's probabilities, scores, text
    <out-dir>/DOC_LINE_DECIDE.summary.json         agreement with the rule view per factor (not gold),
                                                   the quality score against gold_categ beside the rules'
                                                   raw score, the category's fixed and broken lines per
                                                   tag, and this run's requests (statuses, latency)

A document whose requests do not all succeed gets no answers; the run goes on and exits 1, and
``--resume`` asks only the documents still missing. The paradata (atrium-project#84 decisions 1, 2 and 4)
name every file read and written by name and SHA-512, keep only what shaped the answers in ``config`` (on
``--records`` the perplexity model too; where the model was served is in the summary), the sets and the
selection rule in ``parameters`` and the ``--sample-rate`` draw in ``limits``::

    python3 tools/decide_lines.py --write-question-sets
    python3 tools/decide_lines.py --input data_samples/DOC_LINE_CATEG --out-dir /tmp/decide \\
        --decide --model clef-oQ8e --served-on ufal-endpoint      # URL from $DECISION_MODEL_URL
    python3 tools/decide_lines.py --records data_samples/RECORD --out-dir /tmp/decide --decide --model clef-oQ8e

``categ``, ``quality_score``, the record and every other output stay untouched. Which archive text may go to which
server is settled on ufal/atrium-project#83; the three sample documents are public.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import statistics
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping, Optional, Sequence, Tuple

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import classify_TEXT as _lc  # noqa: E402
import decision_client as dc  # noqa: E402 — vendored from atrium-page-classification (tests/test_vendored_decision_parity.py)
import text_util as _tu  # noqa: E402
from tools.recategorize_from_csv import (  # noqa: E402
    _is_fast_track,
    _load_lang_config,
    _rescore_row,
    coerce_constants,
    read_config_constants,
    validate_constants,
)

TAGS = ("S1", "S2", "S3", "S4", "S5")

#: The six late gates (docs/reference/categorization_rules.md, "Late gates (9a–9f)").
LATE_GATE_RULES = (
    "rule_wqx_rot",  # 9a
    "rule_vowelless",  # 9b
    "rule_ledger_fragmentation",  # 9c
    "rule_mid_uppercase",  # 9d (unreachable today: gate 7 returns first)
    "rule_bigram_run",  # 9e
    "rule_fragment_tokens",  # 9f
)
PP_COLUMNS = ("pp_dedup", "pp_surrounded_trash", "pp_inverted_run", "pp_page_context")
CZECH_OR_SLOVAK = frozenset({"ces", "slk"})

SET_FORMAT = "atrium-decision-set/1"
ANSWERS_FORMAT = "atrium-decisions/1"
VIEW = "line"
#: The question sets and their versions (``decisions/<name>.v<N>.json``).
SET_VERSIONS: Dict[str, int] = {"line_quality": 2, "line_category": 1}
#: What a request adds to the state: the line, its neighbours on the page, FastText's raw label.
LINE_INPUTS = ("line_text", "context_lines", "detected_language")

SELECT_COLUMNS = [
    "file",
    "page_num",
    "line_num",
    "tags",
    "categ",
    "line_categ",
    "reason",
    "raw_quality_score",
    "quality_score",
    "valid_word_ratio",
    "word_count",
    "original_lang",
    "orig_lang_score",
    "fired_late_gates",
    "pp_flags",
    "gold_categ",
    "text",
]


# ── the raw score ─────────────────────────────────────────────────────────────────────────────


@contextmanager
def capture_raw_quality() -> Iterator[Dict[str, Any]]:
    """Record the score ``categorize_line`` receives, before it clamps it into its band, and its reason.

    ``score_line`` returns only the clamped score, so 0.80 can mean any raw value above the Noisy
    band. This wraps the one function and delegates to it unchanged: the scoring is production's."""
    seen: Dict[str, Any] = {"qs": None, "reason": None}
    original = _lc.categorize_line

    def recording(qs, *args, **kwargs):
        seen["qs"] = float(qs)
        result = original(qs, *args, **kwargs)
        if isinstance(result, tuple) and len(result) == 3:
            seen["reason"] = result[2]  # score_line asks for the cascade's reason; the row does not keep it
        return result

    _lc.categorize_line = recording
    try:
        yield seen
    finally:
        _lc.categorize_line = original


# ── tagging (pure) ────────────────────────────────────────────────────────────────────────────


def _flag(value: Any) -> bool:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _float(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return default if math.isnan(number) else number


def tag_line(
    stored: Mapping[str, Any],
    rescored: Mapping[str, Any],
    fired: Iterable[str],
    raw_qs: Optional[float],
    margin: float = 0.05,
    foreign_min: float = 0.85,
) -> List[str]:
    """The tags of one line: *stored* is the CSV row, *rescored* its per-line re-score."""
    tags: List[str] = []
    stored_categ = str(stored.get("categ", ""))
    line_categ = str(rescored.get("categ", ""))
    text = str(rescored.get("text", stored.get("text", "")) or "")
    words = int(_float(rescored.get("word_count", len(text.split()))))

    if words <= _tu.ISOLATED_CHAR_MIN_TOKENS and not _tu.has_cz_diacs(text) and stored_categ in ("Clear", "Noisy"):
        tags.append("S1")
    if set(fired) & set(LATE_GATE_RULES) and line_categ != "Trash":
        tags.append("S2")
    valid = _float(rescored.get("valid_word_ratio"), default=float("nan"))
    near_band = raw_qs is not None and abs(raw_qs - _tu.CATEG_TRASH_SCORE_MAX) <= margin
    near_valid = not math.isnan(valid) and abs(valid - _tu.MOSTLY_READABLE_VALID_MIN) <= margin
    if near_band or near_valid:
        tags.append("S3")
    base = _tu._lang_base(str(stored.get("original_lang", "") or ""))
    if (
        base
        and base not in CZECH_OR_SLOVAK
        and _float(stored.get("orig_lang_score")) >= foreign_min
        and stored_categ == "Noisy"
    ):
        tags.append("S4")
    if any(_flag(stored.get(col)) for col in PP_COLUMNS):
        tags.append("S5")
    return tags


# ── one document ──────────────────────────────────────────────────────────────────────────────


def _gold_key(row: Mapping[str, Any]) -> Tuple[str, int, int]:
    return str(row.get("file", "")), int(_float(row.get("page_num"))), int(_float(row.get("line_num")))


def read_gold(path: Path) -> Dict[Tuple[str, int, int], str]:
    """``gold_categ`` of a gold sidecar by ``(file, page_num, line_num)``; rows without one are left out."""
    with path.open(newline="", encoding="utf-8") as handle:
        return {_gold_key(r): r["gold_categ"] for r in csv.DictReader(handle) if r.get("gold_categ")}


def _new_counts() -> Dict[str, Any]:
    return {
        "documents": 0,
        "lines": 0,
        "fast_track": 0,
        "scored": 0,
        "tagged": 0,
        "drift": 0,
        "per_tag": Counter(),
        "per_tag_stored": {tag: Counter() for tag in TAGS},
        "tag_count": Counter(),
        "pairs": Counter(),
        "block_units": 0,
        "gold_lines": 0,
        "gold_per_tag": {tag: Counter() for tag in TAGS},
        "gold_untagged": Counter(),
    }


def scored_lines(
    rows: Sequence[Mapping[str, Any]],
    expected_langs,
    known_bases,
    gold: Optional[Mapping[Tuple[str, int, int], str]] = None,
) -> Iterator[Dict[str, Any]]:
    """Re-score the rows of one document, in order, as the production scorer does.

    Yields ``row`` (as stored), ``rescored`` (``None`` for a fast-track line the pre-filter answered),
    ``fired`` (the rules that fired), ``raw_qs`` (the score before the clamp), ``reason``, ``gold_categ``
    and ``index`` (the row's position). With *gold*, only the gold lines are yielded."""
    with capture_raw_quality() as raw:
        for index, row in enumerate(rows):
            gold_categ = gold.get(_gold_key(row)) if gold is not None else None
            if gold is not None and gold_categ is None:
                continue
            line: Dict[str, Any] = {"index": index, "row": row, "gold_categ": gold_categ}
            if _is_fast_track(row):
                line.update(rescored=None, fired=frozenset(), raw_qs=None, reason=None)
                yield line
                continue
            raw["qs"], raw["reason"] = None, None
            with _tu.rule_fire_capture() as fired:
                rescored = _rescore_row(row, expected_langs, known_bases)
            line.update(rescored=rescored, fired=frozenset(fired), raw_qs=raw["qs"], reason=raw["reason"])
            yield line


# ── record 2.0 input ──────────────────────────────────────────────────────────────────────────

#: The model-derived inputs of a line, as the record builder gets them: FastText's raw label and
#: score and the language model's perplexity, for each cleaned line given.
ModelInputs = Callable[[Sequence[str]], List[Tuple[str, float, float]]]


def service_model_inputs(texts: Sequence[str]) -> List[Tuple[str, float, float]]:
    """The service's own models (``service.text_inference.text_manager``), loaded once: FastText on
    the lower-cased line and the perplexity model in ``PPL_BATCH_LINES`` batches, as
    ``TextModelManager._classify_lines`` scores a record's lines (``POST /score_record``)."""
    import tool_limits  # noqa: PLC0415
    from service.text_inference import text_manager  # noqa: PLC0415 — torch, transformers, fasttext

    text_manager.load_models(layout=False)
    texts = list(texts)
    batch = tool_limits.PPL_BATCH_LINES.get()
    ppls: List[float] = []
    for start in range(0, len(texts), batch):
        ppls.extend(
            _tu.calculate_perplexity_batch(
                texts[start : start + batch], text_manager.ppl_model, text_manager.ppl_tokenizer, text_manager.device
            )
        )
    out = []
    for text, ppl in zip(texts, ppls, strict=True):
        labels, scores = text_manager.ft_model.predict([text.lower()], k=1)
        out.append((labels[0][0].replace("__label__", ""), float(scores[0][0]), float(ppl)))
    return out


def _fast_track(doc_id: str, page: str, line: int, clean: str, original: str, categ: str) -> Dict[str, Any]:
    """The batch's row for a line the pre-filter settled (``Empty``, ``Non-text``), as a dict."""
    return dict(
        zip(_lc.CSV_HEADER, _lc._fast_track_row(doc_id, page, line, clean, original, "", "", categ), strict=True)
    )


def record_passes(entries: Sequence[Mapping[str, Any]], pages: Sequence[str]) -> List[Dict[str, Any]]:
    """The record builder's document passes (``record_scoring.document_passes``) over one record's
    scored lines, keeping what that function drops: per line, the category after the passes and the
    ``pp_*`` flags that say which pass changed it. The same frame, the same two functions."""
    if not entries:
        return []
    import pandas as pd  # noqa: PLC0415

    order = {page: number for number, page in enumerate(dict.fromkeys(pages), start=1)}
    frame = pd.DataFrame(
        [
            {
                "entry": index,
                "page_num": order[page],
                "line_num": index + 1,
                "text": str(entry.get("text") or ""),
                "categ": entry.get("category"),
                "quality_score": float(entry.get("quality_score") or 0.0),
                "lang_score": float(entry.get("lang_score") or 0.0),
                "original_lang": str(entry.get("original_lang") or ""),
                "perplex": float(entry.get("perplexity") or 0.0),
                "word_weird": float(entry.get("word_weird") or 0.0),
                "rot_ratio": _tu.compute_rotatable_ratio(str(entry.get("text") or "")),
            }
            for index, (entry, page) in enumerate(zip(entries, pages, strict=True))
        ]
    )
    frame = _lc.apply_document_postprocessing(_lc.apply_page_perplexity_blend(frame))
    out: List[Dict[str, Any]] = [{} for _ in entries]
    for _, row in frame.iterrows():
        out[int(row["entry"])] = {"categ": row["categ"], **{col: bool(row.get(col, False)) for col in PP_COLUMNS}}
    return out


def record_lines(
    record: Mapping[str, Any],
    model_inputs: ModelInputs,
    expected_langs,
    known_bases,
    gold: Optional[Mapping[Tuple[str, int, int], str]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """A record 2.0's lines as the batch's ``DOC_LINE_CATEG`` rows and the lines ``scored_lines``
    yields, so one selector serves both inputs.

    Every line with text is scored, in record order, as the record builder scored it
    (``record_scoring.select_lines``, block units included): the pre-filter, the model-derived inputs
    from *model_inputs*, ``classify_TEXT.score_line`` inside ``text_util.rule_fire_capture()`` (the
    fired rules, the score before its clamp), then the record's document passes. A row's ``categ`` is
    the record's (what the pipeline stored), its ``pp_*`` flags the passes'; ``rescored`` is the
    per-line verdict. A line whose passes give another category than the record's is drift: the
    record was built by other code, constants or model numbers. ``unit`` marks a block scored as one
    unit, which is not a line. With *gold*, only the gold lines are yielded."""
    from record_scoring import select_lines  # noqa: PLC0415

    doc_id = str(record.get("doc_id") or "")
    stored = {(str(r.get("page")), r.get("line")): r for r in record.get("lines") or [] if isinstance(r, dict)}
    selection = select_lines(dict(record))
    keys = [(page, line, text) for page, rows in selection.by_page.items() for line, text in rows]
    prepared = [_tu.pre_filter_line(text) for _, _, text in keys]
    asked = [clean for category, clean in prepared if category == "Process"]
    inputs = iter(model_inputs(asked) if asked else [])
    rows: List[Dict[str, Any]] = []
    scored: List[Dict[str, Any]] = []
    entries: List[Dict[str, Any]] = []
    with capture_raw_quality() as raw:
        for (page, line, text), (category, clean) in zip(keys, prepared, strict=True):
            if category != "Process":
                row = _fast_track(doc_id, page, line, clean, text, category)
                scored.append({"rescored": None, "fired": frozenset(), "raw_qs": None, "reason": None})
                entries.append(
                    {
                        "text": clean,
                        "category": category,
                        "quality_score": 0.0,
                        "lang_score": 0.0,
                        "original_lang": "N/A",
                        "perplexity": 0.0,
                        "word_weird": 0.0,
                    }
                )
            else:
                lang, lang_score, ppl = next(inputs)
                raw["qs"], raw["reason"] = None, None
                with _tu.rule_fire_capture() as fired:
                    sig = _lc.score_line(
                        text_content=clean,
                        original_text=text,
                        original_lang=lang,
                        original_lang_score=lang_score,
                        perplexity=ppl,
                        known_lang_bases=known_bases,
                        expected_langs=expected_langs,
                    )
                row = _lc.row_from_signals(
                    sig,
                    file_id=doc_id,
                    page_id=page,
                    line_num=line,
                    text_content=clean,
                    original_text=text,
                    split_ws="",
                    split_we="",
                    original_lang=lang,
                    original_lang_score=lang_score,
                )
                scored.append(
                    {"rescored": dict(row), "fired": frozenset(fired), "raw_qs": raw["qs"], "reason": raw["reason"]}
                )
                entries.append(
                    {
                        "text": clean,
                        "category": sig["categ"],
                        "quality_score": round(sig["quality_score"], 4),
                        "lang_score": round(sig["lang_score"], 4),
                        "original_lang": lang,
                        "perplexity": round(sig["perplex"], 2),
                        "word_weird": round(sig["word_weird"], 4),
                    }
                )
            rows.append(row)
    passed = record_passes(entries, [page for page, _, _ in keys])
    lines: List[Dict[str, Any]] = []
    for index, ((page, line, _text), row, after, extra) in enumerate(zip(keys, rows, passed, scored, strict=True)):
        record_row = stored.get((page, line)) or {}
        row.update({col: after[col] for col in PP_COLUMNS})
        row["categ"] = record_row.get("categ", after["categ"])
        key = (doc_id, int(_float(page)), int(line))
        gold_categ = gold.get(key) if gold is not None else None
        if gold is not None and gold_categ is None:
            continue
        lines.append(
            {
                "index": index,
                "row": row,
                "gold_categ": gold_categ,
                "unit": record_row.get("unit"),
                "drift": after["categ"] != row["categ"],
                **extra,
            }
        )
    return rows, lines


def read_record(path: Path) -> Dict[str, Any]:
    """A record 2.0 (``atrium_document.validate_document``); a 1.x record is refused, not migrated."""
    from atrium_document import validate_document  # noqa: PLC0415

    record = json.loads(path.read_text(encoding="utf-8-sig"))
    if not str(record.get("schema_version", "")).startswith("2."):
        raise ValueError(f"{path.name}: record schema {record.get('schema_version')!r}, not 2.x")
    validate_document(record)
    return record


def document_lines(
    path: Path,
    expected_langs,
    known_bases,
    gold: Optional[Mapping[Tuple[str, int, int], str]] = None,
    model_inputs: Optional[ModelInputs] = None,
) -> Tuple[Dict[str, str], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """``(subject, rows, lines)`` of one input: a ``DOC_LINE_CATEG`` CSV (its rows re-scored) or a
    record 2.0 (its lines scored with *model_inputs*). The subject is the document as its record
    names it: ``doc_id``, and the original by file name and SHA-512 when the record carries both
    (atrium-project#84 decision 2: the file's name next to its hash)."""
    if path.suffix.lower() == ".json":
        record = read_record(path)
        rows, lines = record_lines(record, model_inputs or service_model_inputs, expected_langs, known_bases, gold)
        subject = {"doc_id": str(record["doc_id"])}
        source = record.get("source") or {}
        if source.get("sha512") and source.get("filename"):
            subject["source_filename"] = str(source["filename"])
            subject["source_sha512"] = str(source["sha512"])
        return subject, rows, lines
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    subject = {"doc_id": str(rows[0].get("file") or path.stem) if rows else path.stem}
    lines = list(scored_lines(rows, expected_langs, known_bases, gold))
    for line in lines:
        rescored = line["rescored"]
        stored = line["row"]
        pp = any(_flag(stored.get(col)) for col in PP_COLUMNS)
        line["drift"] = rescored is not None and rescored.get("categ") != stored.get("categ") and not pp
        line["unit"] = None
    return subject, rows, lines


def process_document(
    path: Path,
    expected_langs,
    known_bases,
    gold: Optional[Mapping[Tuple[str, int, int], str]] = None,
    margin: float = 0.05,
    foreign_min: float = 0.85,
    model_inputs: Optional[ModelInputs] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Tag every line of one input (a ``DOC_LINE_CATEG`` CSV or a record 2.0); returns (selected rows, counts)."""
    counts = _new_counts()
    selected: List[Dict[str, Any]] = []
    _subject, _rows, lines = document_lines(path, expected_langs, known_bases, gold, model_inputs)
    counts["documents"] = 1
    for line in lines:
        row, rescored, fired, gold_categ = line["row"], line["rescored"], line["fired"], line["gold_categ"]
        raw = {"qs": line["raw_qs"], "reason": line["reason"]}
        counts["lines"] += 1
        if rescored is None:
            counts["fast_track"] += 1
            continue
        if line.get("unit"):
            counts["block_units"] += 1
            continue
        counts["scored"] += 1
        tags = tag_line(row, rescored, fired, raw["qs"], margin, foreign_min)
        pp = [col for col in PP_COLUMNS if _flag(row.get(col))]
        if line.get("drift"):
            counts["drift"] += 1
        if gold_categ is not None:
            counts["gold_lines"] += 1
            target = counts["gold_untagged"] if not tags else None
            if target is not None:
                target[f"{row.get('categ')}→{gold_categ}"] += 1
            for tag in tags:
                counts["gold_per_tag"][tag][f"{row.get('categ')}→{gold_categ}"] += 1
        if not tags:
            continue
        counts["tagged"] += 1
        counts["tag_count"][len(tags)] += 1
        for tag in tags:
            counts["per_tag"][tag] += 1
            counts["per_tag_stored"][tag][str(row.get("categ"))] += 1
        for i, a in enumerate(tags):
            for b in tags[i + 1 :]:
                counts["pairs"][f"{a}+{b}"] += 1
        selected.append(
            {
                "file": row.get("file"),
                "page_num": row.get("page_num"),
                "line_num": row.get("line_num"),
                "tags": "|".join(tags),
                "categ": row.get("categ"),
                "line_categ": rescored.get("categ"),
                "reason": raw["reason"] or "",
                "raw_quality_score": f"{raw['qs']:.4f}" if raw["qs"] is not None else "",
                "quality_score": rescored.get("quality_score"),
                "valid_word_ratio": rescored.get("valid_word_ratio"),
                "word_count": rescored.get("word_count"),
                "original_lang": row.get("original_lang"),
                "orig_lang_score": row.get("orig_lang_score"),
                "fired_late_gates": "|".join(r for r in LATE_GATE_RULES if r in fired),
                "pp_flags": "|".join(pp),
                "gold_categ": gold_categ or "",
                "text": rescored.get("text", row.get("text")),
            }
        )
    return selected, counts


def _merge(total: Dict[str, Any], part: Mapping[str, Any]) -> None:
    for key, value in part.items():
        if isinstance(value, Counter):
            total[key].update(value)
        elif isinstance(value, dict):
            for tag, counter in value.items():
                total[key][tag].update(counter)
        else:
            total[key] += value


# ── the run ───────────────────────────────────────────────────────────────────────────────────

_WORKER: Dict[str, Any] = {}


def _init_worker(config_path: str, gold_path: Optional[str], margin: float, foreign_min: float) -> None:
    expected_langs, known_bases = _load_lang_config(config_path)
    constants = coerce_constants(read_config_constants(config_path))
    validate_constants(constants)
    _WORKER.update(
        expected_langs=expected_langs,
        known_bases=known_bases,
        constants=constants,
        gold=read_gold(Path(gold_path)) if gold_path else None,
        margin=margin,
        foreign_min=foreign_min,
    )


def _work(path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    w = _WORKER
    with _tu.override_constants(w["constants"]):
        return process_document(
            Path(path),
            w["expected_langs"],
            w["known_bases"],
            w["gold"],
            w["margin"],
            w["foreign_min"],
            w.get("model_inputs"),
        )


def input_files(path: Path, recursive: bool = False, records: bool = False) -> List[Path]:
    """*path* itself if it is a file, else the ``*.csv`` (with *records*, the ``*.json``) under it (with
    *recursive*, in subfolders too), sorted."""
    if path.is_file():
        return [path]
    pattern = "*.json" if records else "*.csv"
    return sorted(path.rglob(pattern) if recursive else path.glob(pattern))


def run(
    inputs: Sequence[Path],
    out_dir: Path,
    config_path: Path,
    gold_path: Optional[Path] = None,
    workers: int = 1,
    margin: float = 0.05,
    foreign_min: float = 0.85,
    progress: bool = False,
    model_inputs: Optional[ModelInputs] = None,
) -> Dict[str, Any]:
    """Tag the lines of *inputs*; write the selection CSV and the counts JSON; return the counts. An
    input that cannot be read (a record that is not 2.0) is reported in ``failed``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    total = _new_counts()
    failed: List[Tuple[str, str]] = []
    gold_docs = None
    if gold_path:
        gold_docs = {key[0] for key in read_gold(gold_path)}
        inputs = [p for p in inputs if p.stem.split(".")[0] in gold_docs]
    args = (str(config_path), str(gold_path) if gold_path else None, margin, foreign_min)
    select_path = out_dir / "DOC_LINE_DECIDE_SELECT.csv"
    with select_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=SELECT_COLUMNS)
        writer.writeheader()
        if workers > 1:
            with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=args) as pool:
                results: Iterable = pool.map(_work, [str(p) for p in inputs], chunksize=4)
                for index, (selected, counts) in enumerate(results, start=1):
                    writer.writerows(selected)
                    _merge(total, counts)
                    if progress and index % 100 == 0:
                        print(f"{index}/{len(inputs)} documents", file=sys.stderr)
        else:
            _init_worker(*args)
            _WORKER["model_inputs"] = model_inputs
            for index, path in enumerate(inputs, start=1):
                try:
                    selected, counts = _work(str(path))
                except (ValueError, KeyError) as exc:  # a record that is not 2.0, or does not validate
                    failed.append((path.name, f"input: {exc}"))
                    continue
                writer.writerows(selected)
                _merge(total, counts)
                if progress and index % 100 == 0:
                    print(f"{index}/{len(inputs)} documents", file=sys.stderr)
    report = _report(total, inputs, config_path, gold_path, margin, foreign_min)
    report["failed"] = failed
    (out_dir / "decide_lines_counts.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return report


def _sha512(path: Path) -> str:
    return hashlib.sha512(Path(path).read_bytes()).hexdigest()


def _report(total, inputs, config_path, gold_path, margin, foreign_min) -> Dict[str, Any]:
    scored = total["scored"] or 1
    report: Dict[str, Any] = {
        "tool": "tools/decide_lines.py",
        "inputs": {"files": len(inputs)},
        "config": {"name": Path(config_path).name, "sha512": _sha512(config_path)},
        "parameters": {
            "margin": margin,
            "foreign_min": foreign_min,
            "CATEG_TRASH_SCORE_MAX": _tu.CATEG_TRASH_SCORE_MAX,
            "MOSTLY_READABLE_VALID_MIN": _tu.MOSTLY_READABLE_VALID_MIN,
            "ISOLATED_CHAR_MIN_TOKENS": _tu.ISOLATED_CHAR_MIN_TOKENS,
        },
        "documents": total["documents"],
        "lines": total["lines"],
        "fast_track": total["fast_track"],
        "scored": total["scored"],
        "drift": total["drift"],
        "block_units": total["block_units"],
        "tagged": total["tagged"],
        "tagged_share": round(total["tagged"] / scored, 4),
        "per_tag": {tag: total["per_tag"].get(tag, 0) for tag in TAGS},
        "per_tag_share": {tag: round(total["per_tag"].get(tag, 0) / scored, 4) for tag in TAGS},
        "per_tag_stored_categ": {tag: dict(total["per_tag_stored"][tag]) for tag in TAGS},
        "lines_by_tag_count": {str(k): v for k, v in sorted(total["tag_count"].items())},
        "pairs": dict(total["pairs"]),
    }
    if gold_path:
        gold: Dict[str, Any] = {
            "name": Path(gold_path).name,
            "sha512": _sha512(gold_path),
            "lines": total["gold_lines"],
        }
        for tag in TAGS:
            cells = total["gold_per_tag"][tag]
            n = sum(cells.values())
            wrong = sum(v for k, v in cells.items() if k.split("→")[0] != k.split("→")[1])
            gold[tag] = {
                "lines": n,
                "rule_wrong": wrong,
                "rule_error": round(wrong / n, 4) if n else None,
                "stored→gold": dict(cells),
            }
        cells = total["gold_untagged"]
        n = sum(cells.values())
        wrong = sum(v for k, v in cells.items() if k.split("→")[0] != k.split("→")[1])
        gold["untagged"] = {"lines": n, "rule_wrong": wrong, "rule_error": round(wrong / n, 4) if n else None}
        report["gold"] = gold
    return report


# ── the decision questions (#10 Phase B) ──────────────────────────────────────────────────────

QUESTION_DIR = _ROOT / "decisions"
QUALITY_SET_FILE = QUESTION_DIR / "line_quality.v2.json"
QUALITY_VERSION = SET_VERSIONS["line_quality"]
CATEGORY_SET_FILE = QUESTION_DIR / "line_category.v1.json"
SET_FILES = {"line_quality": QUALITY_SET_FILE, "line_category": CATEGORY_SET_FILE}
GENERATED_BY = "tools/decide_lines.py --write-question-sets"

#: What the state says about every line. The rules' signals are never sent: the model judges the text.
LINE_TASK = (
    "Judge the OCR text of `line`, one line recognised from a scanned page of an archaeological report "
    "or related material from a Czech archive (1920–2020). `before` and `after` are its neighbours on the page."
)

#: The degradations of a line, as a reader would name what the rule detectors measure (RULE_VIEW).
FACTORS: Dict[str, str] = {
    "f_symbols": "Does `line` contain stray symbols or punctuation that are not part of any word (e.g. ¦ § ~ ^ |)?",
    "f_digits": "Are digits mixed into words, or is `line` mostly numbers and fragments where words are expected?",
    "f_repeated": "Does `line` contain runs of one repeated character or letter pair (e.g. `iiii`, `ididid`)?",
    "f_few_vowels": "Does `line` contain letter strings with too few vowels to be words (e.g. `HRPSTK`, `vfrbn`)?",
    "f_gibberish": "Does `line` contain letter strings that are not words in any language?",
    "f_case": "Are capital letters out of place inside words (e.g. `dalSÍ`)?",
    "f_misread_letters": "Are some letters misread in otherwise recognisable words "
    "(e.g. `fraament okraie` for `fragment okraje`, or lost diacritics)?",
    "f_split_merged": "Are words broken into fragments, or run together without spaces?",
    "f_inverted_letters": "Is `line` made of letter shapes and combinations that no word uses (many w, x, q, "
    "or symbols in place of letters), as OCR gives for text it read upside down or mirrored?",
    "f_script_misread": "Are nearly all letters of `line` wrong while its word lengths and spacing still look "
    "like writing, as OCR gives when it reads handwriting as print?",
}
#: What the quality set is about, recorded in it: the text, not the page (ufal/atrium-project#83).
QUALITY_SCOPE = (
    "text quality only: what the OCR text of the line shows. The page's orientation and script are its form, "
    "read from the image by atrium-page-classification (B4 orientation, B3 elements); f_inverted_letters and "
    "f_script_misread name patterns in the text and assert nothing about the page"
)
#: Context, not a degradation: a clean foreign line is not damaged (S4).
CONTEXT: Dict[str, str] = {"f_foreign": "Is `line` written in a language other than Czech or Slovak?"}
QUALITY_INSTRUCTIONS = "How good is the OCR text of `line`?"
QUALITY_LEVELS = (
    "garbage: no recognisable words",
    "mostly garbage: a few words can be recognised",
    "damaged: readable with effort, many errors",
    "minor errors: readable, with a few wrong letters or symbols",
    "clean: the text is correct",
)
QUALITY_MAX = len(QUALITY_LEVELS) - 1
CATEGORY_INSTRUCTIONS = "Which category describes `line`?"
#: The categories asked; ``Empty`` stays deterministic (the pre-filter answers it).
ASKED_CATEGORIES = ("Clear", "Noisy", "Trash", "Non-text")

#: Which fired rules and detector columns make a factor "seen by the rules". Not gold: the rules'
#: view, to measure agreement against. ``f_script_misread`` has none.
RULE_VIEW: Dict[str, Tuple[Tuple[str, ...], Tuple[str, ...]]] = {
    # factor: (rules that fired, detector columns > 0 or true)
    "f_symbols": (("rule_garbage_density",), ("_strange_symbols",)),
    "f_digits": (("rule_ledger_fragmentation",), ("ldl_fuses",)),
    "f_repeated": (("rule_bigram_run",), ("repeated",)),
    "f_few_vowels": (("rule_vowelless", "rule_allcaps"), ("allcaps_novowel",)),
    "f_gibberish": ((), ("gibberish",)),
    "f_case": (("rule_mid_uppercase",), ("upper",)),
    "f_misread_letters": (("rule_damaged_token",), ("damaged",)),
    "f_split_merged": (("rule_fragment_tokens",), ("fused_words",)),
    "f_inverted_letters": (("rule_inverted", "rule_wqx_rot"), ("weird_wx",)),
}


def line_category_definitions() -> Dict[str, str]:
    """The asked categories with their definitions from the vendored vocabulary."""
    import atrium_vocab  # noqa: PLC0415

    concepts = atrium_vocab.CONCEPTS["line-category"]
    return {name: concepts[name]["definition"]["en"] for name in ASKED_CATEGORIES}


def quality_questions() -> Dict[str, Dict[str, Any]]:
    """The quality set asked of every line: the ten factors and ``f_foreign`` as yes/no, then the 0–4 score."""
    items: Dict[str, Dict[str, Any]] = {qid: dc.noul(text) for qid, text in {**FACTORS, **CONTEXT}.items()}
    items["quality"] = dc.score(QUALITY_INSTRUCTIONS, QUALITY_LEVELS)
    return dc.questions(items)


def category_questions() -> Dict[str, Dict[str, Any]]:
    """The category set, asked of the S1–S5 lines only: one choice among ``ASKED_CATEGORIES``."""
    return dc.questions({"line_category": dc.choice(CATEGORY_INSTRUCTIONS, line_category_definitions())})


def line_questions(tagged: bool) -> Dict[str, Dict[str, Any]]:
    """One line's request: the quality set, plus the category choice for an S1–S5 line."""
    return dc.questions({**quality_questions(), **category_questions()}) if tagged else quality_questions()


def canonical_sha512(value: Any) -> str:
    """SHA-512 of the canonical JSON of *value*: sorted keys, no spaces, UTF-8."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha512(text.encode("utf-8")).hexdigest()


def line_view(questions: Mapping[str, Any]) -> Dict[str, Any]:
    """The one view of a line set: one line of text with its context, the fixed state, the questions
    as sent, and the digest of that request shape."""
    state = {"task": LINE_TASK}
    return {
        "level": "line",
        "modality": "text",
        "inputs": list(LINE_INPUTS),
        "state": state,
        "questions": dict(questions),
        "digest": canonical_sha512({"state": state, "questions": questions}),
    }


def question_sets() -> Dict[Path, Dict[str, Any]]:
    """The committed question-set files, as they should read (``decisions/question_set.schema.json``)."""
    import atrium_vocab  # noqa: PLC0415

    quality, category = quality_questions(), category_questions()

    def header(name: str) -> Dict[str, Any]:
        return {
            "format": SET_FORMAT,
            "name": name,
            "version": SET_VERSIONS[name],
            "status": "draft",
            "generated_by": GENERATED_BY,
            "aspect": "text_quality",
        }

    return {
        QUALITY_SET_FILE: {
            **header("line_quality"),
            "sources": [
                {
                    "name": "categorization rules",
                    "path": "docs/reference/categorization_rules.md",
                    "description": (
                        "the factors mirror the rule detectors (#10 plan, Phase B; v2 2026-11-09, the page-level "
                        "factors reworded as text symptoms)"
                    ),
                }
            ],
            "views": {VIEW: line_view(quality)},
            "scope": QUALITY_SCOPE,
            "degradation_factors": list(FACTORS),
            "context": list(CONTEXT),
            "rule_view": {f: {"rules": list(r), "columns": list(c)} for f, (r, c) in RULE_VIEW.items()},
        },
        CATEGORY_SET_FILE: {
            **header("line_category"),
            "sources": [
                {
                    "name": "line-category",
                    "uri": atrium_vocab.scheme_uri("line-category"),
                    "path": "atrium_vocab.py",
                    "description": "the categories and their English definitions; asked of the lines tagged S1–S5",
                }
            ],
            "options": {
                "line_category": {
                    name: {"uri": atrium_vocab.concept_uri("line-category", name)} for name in ASKED_CATEGORIES
                }
            },
            "views": {VIEW: line_view(category)},
        },
    }


def render_question_set(content: Mapping[str, Any]) -> str:
    """One question-set file's text, as committed: indented JSON, non-ASCII kept, a final newline."""
    return json.dumps(content, indent=2, ensure_ascii=False) + "\n"


def write_question_sets() -> List[Path]:
    """Write ``decisions/line_quality.v2.json`` and ``decisions/line_category.v1.json``; return their paths."""
    QUESTION_DIR.mkdir(exist_ok=True)
    written = []
    for path, content in question_sets().items():
        path.write_text(render_question_set(content), encoding="utf-8")
        written.append(path)
    return written


# ── the decision run (#10 Phase C) ────────────────────────────────────────────────────────────


def rule_view(rescored: Mapping[str, Any], fired: Iterable[str], foreign_min: float = 0.85) -> Dict[str, str]:
    """``"1"``/``"0"`` per factor as the rules see the line; ``""`` where they have no view."""
    fired = set(fired)
    text = str(rescored.get("original_text") or rescored.get("text") or "")
    signals = dict(rescored)
    signals["_strange_symbols"] = _tu.detect_strange_symbols(text)
    out: Dict[str, str] = {}
    for factor in FACTORS:
        if factor not in RULE_VIEW:
            out[factor] = ""
            continue
        rules, columns = RULE_VIEW[factor]
        seen = bool(fired & set(rules)) or any(_flag(signals.get(c)) or _float(signals.get(c)) > 0 for c in columns)
        out[factor] = "1" if seen else "0"
    base = _tu._lang_base(str(rescored.get("original_lang", "") or ""))
    foreign = bool(base) and base not in CZECH_OR_SLOVAK and _float(rescored.get("orig_lang_score")) >= foreign_min
    out["f_foreign"] = "1" if foreign else "0"
    return out


def line_state(rows: Sequence[Mapping[str, Any]], index: int, rescored: Mapping[str, Any], window: int = 2):
    """The state of one line: its text, its neighbours on the same page, and FastText's raw label."""
    row = rows[index]
    page = str(row.get("page_num"))

    def neighbour_texts(indices: Iterable[int]) -> List[str]:
        out: List[str] = []
        for i in indices:
            if not 0 <= i < len(rows) or str(rows[i].get("page_num")) != page:
                break
            text = str(rows[i].get("text") or "").strip()
            if text:
                out.append(text)
            if len(out) == window:
                break
        return out

    text = str(rescored.get("text", row.get("text")) or "")
    state: Dict[str, Any] = {"task": LINE_TASK, "line": text}
    original = str(row.get("original_text") or "")
    if original and original != text:
        state["original_text"] = original
    state["before"] = list(reversed(neighbour_texts(range(index - 1, -1, -1))))
    state["after"] = neighbour_texts(range(index + 1, len(rows)))
    state["detected_language"] = str(row.get("original_lang") or "")
    return state


def _sampled(key: Tuple[str, int, int], rate: Optional[float], seed: int) -> bool:
    if rate is None or rate >= 1:
        return True
    digest = hashlib.sha512(f"{seed}:{key[0]}:{key[1]}:{key[2]}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64 < rate


#: The evaluation view of a run, ``DOC_LINE_DECIDE.csv``: per line asked, the key, the tags, the
#: stored, per-line and gold categories, the rules' view, the model's answers and the text. Nothing
#: about the requests: their statuses and latency are counted in the summary only.
DECIDE_COLUMNS = (
    ["file", "page_num", "line_num", "tags", "categ", "line_categ", "gold_categ", "raw_quality_score"]
    + [f"R_{q}" for q in (*FACTORS, *CONTEXT)]
    + [f"P_{q}" for q in (*FACTORS, *CONTEXT)]
    + ["E_quality", "quality", "damage_index", "category"]
    + [f"P_{c}" for c in ASKED_CATEGORIES]
    + ["confidence", "lane", "text"]
)


def answer_json(answer: "dc.Answer") -> Dict[str, Any]:
    """One answer as ``decisions/answers.schema.json`` keeps it: the probabilities and what they give."""
    if answer.type == "choice":
        return {"choice": answer.choice, "probabilities": dict(answer.probabilities)}
    if answer.type == "score":
        return {"score": round(float(answer.score), 4), "probabilities": dict(answer.probabilities)}
    return {"p_true": answer.p_true}


def decide_line(
    client: "dc.DecisionClient",
    rows: Sequence[Mapping[str, Any]],
    line: Mapping[str, Any],
    tags: Sequence[str],
    foreign_min: float = 0.85,
    accept_at: Optional[float] = None,
    review_below: Optional[float] = None,
) -> Tuple["dc.Decision", Optional[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Ask about one line: ``(decision, table row, answers per set)``; the row and the answers are
    empty unless the request succeeded. Never raises for a server problem."""
    row, rescored = line["row"], line["rescored"]
    d = client.decide(line_state(rows, line["index"], rescored), line_questions(bool(tags)))
    if not d.ok:
        return d, None, {}
    answers = {"line_quality": {qid: answer_json(d.answers[qid]) for qid in quality_questions()}}
    if tags:
        answers["line_category"] = {"line_category": answer_json(d.answers["line_category"])}
    out: Dict[str, Any] = {
        "file": row.get("file"),
        "page_num": row.get("page_num"),
        "line_num": row.get("line_num"),
        "tags": "|".join(tags),
        "categ": row.get("categ"),
        "line_categ": rescored.get("categ"),
        "gold_categ": line.get("gold_categ") or "",
        "raw_quality_score": f"{line['raw_qs']:.4f}" if line.get("raw_qs") is not None else "",
        "text": rescored.get("text", row.get("text")),
    }
    out.update({f"R_{q}": v for q, v in rule_view({**row, **rescored}, line["fired"], foreign_min).items()})
    p_factors = {qid: d.answers[qid].p_true for qid in (*FACTORS, *CONTEXT)}
    out.update({f"P_{qid}": p for qid, p in p_factors.items()})
    quality = d.answers["quality"]
    out["E_quality"] = quality.score
    out["quality"] = round(float(quality.score) / QUALITY_MAX, 4)
    out["damage_index"] = round(statistics.fmean(p_factors[f] for f in FACTORS), 4)
    category = d.answers.get("line_category")
    out["category"] = category.choice if category else ""
    for name in ASKED_CATEGORIES:
        out[f"P_{name}"] = category.probabilities.get(name, "") if category else ""
    out["confidence"] = category.confidence if category else ""
    out["lane"] = (
        dc.lane(category.confidence, accept_at, review_below)
        if category and accept_at is not None and review_below is not None
        else ""
    )
    return d, out, answers


@dataclass
class DocumentOutcome:
    """One document's decision run: its subject, the table rows and the answers rows per set (empty
    when it failed), the requests sent, the counts, and why it failed."""

    subject: Dict[str, str]
    table: List[Dict[str, Any]] = field(default_factory=list)
    answers: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)
    decisions: List["dc.Decision"] = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)
    failure: Optional[str] = None


def decide_document(
    client: "dc.DecisionClient",
    path: Path,
    expected_langs,
    known_bases,
    gold: Optional[Mapping[Tuple[str, int, int], str]] = None,
    tags_only: bool = False,
    sample_rate: Optional[float] = None,
    seed: int = 420,
    margin: float = 0.05,
    foreign_min: float = 0.85,
    accept_at: Optional[float] = None,
    review_below: Optional[float] = None,
    model_inputs: Optional[ModelInputs] = None,
) -> DocumentOutcome:
    """Ask the model about the selected lines of one input (a ``DOC_LINE_CATEG`` CSV or a record
    2.0). A request that fails drops the document's answers whole."""
    subject, rows, lines = document_lines(path, expected_langs, known_bases, gold, model_inputs)
    outcome = DocumentOutcome(subject=subject)
    counts = outcome.counts
    for line in lines:
        counts["lines"] += 1
        if line["rescored"] is None:
            counts["fast_track_skipped"] += 1
            continue
        if line.get("unit"):
            counts["block_units_skipped"] += 1
            continue
        counts["drift"] += int(bool(line.get("drift")))
        key = _gold_key(line["row"])
        tags = tag_line(line["row"], line["rescored"], line["fired"], line["raw_qs"], margin, foreign_min)
        if tags_only and not tags:
            counts["not_selected"] += 1
            continue
        if not _sampled(key, sample_rate, seed):
            counts["not_selected"] += 1
            counts["not_sampled"] += 1  # the paradata's `limits` note (sampled)
            continue
        d, row, answers = decide_line(client, rows, line, tags, foreign_min, accept_at, review_below)
        outcome.decisions.append(d)
        if row is None:
            outcome.failure = f"line {key[1]}:{key[2]}: {d.status}: {d.error or 'no answer'}"
            outcome.table, outcome.answers = [], {}
            return outcome
        counts["asked"] += 1
        outcome.table.append(row)
        base = {"page": str(line["row"].get("page_num")), "line": int(_float(line["row"].get("line_num")))}
        for name, items in answers.items():
            entry = dict(base)
            if tags:
                entry["selected_by"] = list(tags)
            entry["answers"] = items
            outcome.answers.setdefault(name, []).append(entry)
    return outcome


def answers_path(out_dir: Path, name: str) -> Path:
    """Where a run writes the answers to set *name*: ``<name>.v<N>.line.answers.jsonl``."""
    return Path(out_dir) / f"{name}.v{SET_VERSIONS[name]}.{VIEW}.answers.jsonl"


def answers_document(subject: Mapping[str, str], name: str, rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """One document's answers to set *name* (``decisions/answers.schema.json``)."""
    return {
        "format": ANSWERS_FORMAT,
        "subject": dict(subject),
        "set": {"name": name, "version": SET_VERSIONS[name], "view": VIEW},
        "lines": [dict(row) for row in rows],
    }


# ── the decision summary ──────────────────────────────────────────────────────────────────────


def _num(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) else number


def _ranks(values: Sequence[float]) -> List[float]:
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    """Spearman's rank correlation (average ranks for ties); None below 3 pairs or without spread."""
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    sx = sum((a - mx) ** 2 for a in rx) ** 0.5
    sy = sum((b - my) ** 2 for b in ry) ** 0.5
    if not sx or not sy:
        return None
    return round(sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True)) / (sx * sy), 4)


def auc(scores: Sequence[float], positive: Sequence[bool]) -> Optional[float]:
    """The probability that a positive scores above a negative (ties count half): Mann–Whitney."""
    pos = [s for s, p in zip(scores, positive, strict=True) if p]
    neg = [s for s, p in zip(scores, positive, strict=True) if not p]
    if not pos or not neg:
        return None
    ranks = _ranks(list(scores))
    rank_sum = sum(r for r, p in zip(ranks, positive, strict=True) if p)
    return round((rank_sum - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)), 4)


def kappa(a: Sequence[bool], b: Sequence[bool]) -> Optional[float]:
    """Cohen's kappa of two yes/no raters."""
    n = len(a)
    if not n:
        return None
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pa, pb = sum(a) / n, sum(b) / n
    expected = pa * pb + (1 - pa) * (1 - pb)
    return round((observed - expected) / (1 - expected), 4) if expected < 1 else None


GOLD_ORDER = {"Trash": 0, "Noisy": 1, "Clear": 2}


def summarise_decisions(rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The figures of one table: the factors against the rule view, the quality score against gold
    beside the rules' raw score, and the category's fixed and broken lines per tag."""
    ok = list(rows)  # every row of the table is a line the model answered
    out: Dict[str, Any] = {"lines": len(rows), "factors": {}}
    for qid in (*FACTORS, *CONTEXT):
        values = [(float(r[f"P_{qid}"]), str(r.get(f"R_{qid}", ""))) for r in ok if _num(r.get(f"P_{qid}")) is not None]
        entry: Dict[str, Any] = {
            "model_rate": round(sum(p >= 0.5 for p, _ in values) / len(values), 4) if values else None
        }
        known = [(p >= 0.5, rv == "1") for p, rv in values if rv in ("0", "1")]
        if known:
            model, rule = [m for m, _ in known], [r for _, r in known]
            both = sum(m and r for m, r in known)
            entry.update(
                {
                    "rule_rate": round(sum(rule) / len(rule), 4),
                    "agreement": round(sum(m == r for m, r in known) / len(known), 4),
                    "kappa": kappa(model, rule),
                    "model_given_rule": round(both / sum(rule), 4) if sum(rule) else None,
                    "rule_given_model": round(both / sum(model), 4) if sum(model) else None,
                }
            )
        out["factors"][qid] = entry
    graded = [r for r in ok if r.get("gold_categ") in GOLD_ORDER and _num(r.get("E_quality")) is not None]
    if graded:
        gold = [GOLD_ORDER[r["gold_categ"]] for r in graded]
        model = [float(r["E_quality"]) for r in graded]
        quality: Dict[str, Any] = {
            "lines": len(graded),
            "spearman_model_gold": spearman(model, gold),
            "auc_clear_model": auc(model, [g == 2 for g in gold]),
            "auc_trash_model": auc([-m for m in model], [g == 0 for g in gold]),
        }
        rule_rows = [
            (float(r["raw_quality_score"]), GOLD_ORDER[r["gold_categ"]])
            for r in graded
            if _num(r.get("raw_quality_score")) is not None
        ]
        if rule_rows:
            rule, rule_gold = [s for s, _ in rule_rows], [g for _, g in rule_rows]
            quality.update(
                {
                    "spearman_rules_gold": spearman(rule, rule_gold),
                    "auc_clear_rules": auc(rule, [g == 2 for g in rule_gold]),
                    "auc_trash_rules": auc([-s for s in rule], [g == 0 for g in rule_gold]),
                }
            )
        out["quality_vs_gold"] = quality
    paired = [
        (float(r["E_quality"]), float(r["raw_quality_score"]))
        for r in ok
        if _num(r.get("E_quality")) is not None and _num(r.get("raw_quality_score")) is not None
    ]
    out["spearman_quality_rules"] = spearman([a for a, _ in paired], [b for _, b in paired])
    indexed = [
        (float(r["damage_index"]), float(r["E_quality"]))
        for r in ok
        if _num(r.get("damage_index")) is not None and _num(r.get("E_quality")) is not None
    ]
    out["spearman_damage_index_quality"] = spearman([a for a, _ in indexed], [b for _, b in indexed])
    categories: Dict[str, Any] = {}
    for tag in TAGS:
        asked = [r for r in ok if r.get("category") and tag in str(r.get("tags", "")).split("|")]
        if not asked:
            continue
        entry = {
            "lines": len(asked),
            "agrees_with_stored": round(sum(r["category"] == r["categ"] for r in asked) / len(asked), 4),
        }
        with_gold = [r for r in asked if r.get("gold_categ")]
        if with_gold:
            fixed = sum(r["categ"] != r["gold_categ"] and r["category"] == r["gold_categ"] for r in with_gold)
            broken = sum(r["categ"] == r["gold_categ"] and r["category"] != r["gold_categ"] for r in with_gold)
            entry.update(
                {
                    "gold_lines": len(with_gold),
                    "rule_wrong": sum(r["categ"] != r["gold_categ"] for r in with_gold),
                    "model_wrong": sum(r["category"] != r["gold_categ"] for r in with_gold),
                    "fixed": fixed,
                    "broken": broken,
                    "mcnemar_p": round(dc.mcnemar_exact(fixed, broken), 6),
                }
            )
        categories[tag] = entry
    out["category_per_tag"] = categories
    return out


def run_figures(outcome: "RunOutcome") -> Dict[str, Any]:
    """This run's requests and documents. Measured here and kept here only: no answer carries them."""
    lat = sorted(outcome.latencies)
    return {
        "requests": sum(outcome.statuses.values()),
        "statuses": dict(outcome.statuses),
        "documents_answered": outcome.answered,
        "documents_resumed": outcome.resumed,
        "documents_failed": len(outcome.failed),
        "latency_ms_p50": lat[len(lat) // 2] if lat else None,
        "latency_ms_p95": lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else None,
        "input_tokens_mean": round(statistics.fmean(outcome.tokens), 1) if outcome.tokens else None,
        "counts": dict(outcome.counts),
    }


SERVED_ON = ("cluster-job", "ufal-endpoint", "local", "other")


def served_on(url: Optional[str], given: Optional[str] = None) -> str:
    """Where the lines went, for the summary's ``this_run``, never the URL: the internal endpoint is not
    published. A fact of the run, not a setting that shaped the answers: not in the paradata `config`."""
    if given:
        return given
    from urllib.parse import urlsplit  # noqa: PLC0415

    host = urlsplit(url or "").hostname or ""
    return "local" if host in ("127.0.0.1", "localhost", "::1") else "other"


@dataclass
class RunOutcome:
    """What one decision run did. The requests' statuses, latencies and input tokens are this run's only."""

    statuses: Counter = field(default_factory=Counter)
    latencies: List[float] = field(default_factory=list)
    tokens: List[float] = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)
    answered: int = 0
    resumed: int = 0
    failed: List[Tuple[Path, str]] = field(default_factory=list)
    written: List[Path] = field(default_factory=list)


def done_documents(out_dir: Path) -> set:
    """The documents already answered in *out_dir* (``--resume``): every line asked gets the quality
    set, so its answers file names them."""
    path = answers_path(out_dir, "line_quality")
    if not path.is_file():
        return set()
    return {json.loads(line)["subject"]["doc_id"] for line in path.read_text(encoding="utf-8").splitlines() if line}


def run_decide(
    inputs: Sequence[Path],
    out_dir: Path,
    config_path: Path,
    client: "dc.DecisionClient",
    gold_path: Optional[Path] = None,
    tags_only: bool = False,
    sample_rate: Optional[float] = None,
    seed: int = 420,
    margin: float = 0.05,
    foreign_min: float = 0.85,
    accept_at: Optional[float] = None,
    review_below: Optional[float] = None,
    resume: bool = False,
    progress: bool = False,
    model_inputs: Optional[ModelInputs] = None,
) -> Tuple[Dict[str, Any], RunOutcome]:
    """Ask the model about the selected lines of *inputs*; append each document's answers and table
    rows once all its requests have succeeded; return (the table's summary, the run's outcome)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    table = out_dir / "DOC_LINE_DECIDE.csv"
    paths = {name: answers_path(out_dir, name) for name in SET_VERSIONS}
    if not resume and (table.exists() or any(p.exists() for p in paths.values())):
        raise SystemExit(f"{out_dir} already holds a run; pass --resume to continue it or choose another --out-dir")
    done = done_documents(out_dir) if resume else set()
    if gold_path:
        gold_docs = {key[0] for key in read_gold(gold_path)}
        inputs = [p for p in inputs if p.stem.split(".")[0] in gold_docs]
    _init_worker(str(config_path), str(gold_path) if gold_path else None, margin, foreign_min)
    w = _WORKER
    outcome = RunOutcome(written=[*paths.values(), table])
    new_file = not table.exists()
    with table.open("a", newline="", encoding="utf-8") as handle, _tu.override_constants(w["constants"]):
        writer = csv.DictWriter(handle, fieldnames=DECIDE_COLUMNS, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        for index, path in enumerate(inputs, start=1):
            if path.stem.split(".")[0] in done:
                outcome.resumed += 1
                continue
            try:
                doc = decide_document(
                    client,
                    path,
                    w["expected_langs"],
                    w["known_bases"],
                    w["gold"],
                    tags_only,
                    sample_rate,
                    seed,
                    margin,
                    foreign_min,
                    accept_at,
                    review_below,
                    model_inputs,
                )
            except (ValueError, KeyError) as exc:  # a record that is not 2.0, or does not validate
                outcome.failed.append((path, f"input: {exc}"))
                continue
            for d in doc.decisions:
                outcome.statuses[d.status] += 1
                if d.ok and d.latency_ms is not None:
                    outcome.latencies.append(float(d.latency_ms))
                if d.input_tokens is not None:
                    outcome.tokens.append(float(d.input_tokens))
            outcome.counts.update(doc.counts)
            if doc.failure:
                outcome.failed.append((path, doc.failure))
            else:
                writer.writerows(doc.table)
                handle.flush()
                for name, rows in doc.answers.items():
                    with paths[name].open("a", encoding="utf-8") as answers:
                        answers.write(json.dumps(answers_document(doc.subject, name, rows), ensure_ascii=False) + "\n")
                outcome.answered += 1
            if progress:
                shown = doc.failure or f"{doc.counts.get('asked', 0)} lines asked"
                print(f"[{index}/{len(inputs)}] {path.name}: {shown}", file=sys.stderr)
    with table.open(newline="", encoding="utf-8") as handle:
        summary = summarise_decisions(list(csv.DictReader(handle)))
    return summary, outcome


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name) or default)
    except ValueError:
        return default


def default_config_path() -> Path:
    """``LANGID_CONFIG``, else ``setup/config.txt``: the config file the service and the batch stages read."""
    # The rule of tool_limits.config_path(), written out rather than imported: importing tool_limits
    # checks every limit variable in the environment, and a malformed one this tool never reads would
    # stop it. tests/test_decide_lines.py keeps the two in step.
    return Path(os.getenv("LANGID_CONFIG", str(_ROOT / "setup" / "config.txt")))


def build_parser() -> argparse.ArgumentParser:
    """The command line; ``--config`` defaults to ``LANGID_CONFIG`` as read when the parser is built."""
    parser = argparse.ArgumentParser(
        description="Tag the lines a decision model would be asked about, and ask it (#10)."
    )
    parser.add_argument("--write-question-sets", action="store_true", help="regenerate decisions/line_*.json and exit")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--input", type=Path, help="a DOC_LINE_CATEG directory or one CSV")
    source.add_argument("--records", type=Path, help="a folder of records 2.0 (*.json) or one record")
    parser.add_argument("--recursive", action="store_true")
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument(
        "--config",
        type=Path,
        default=default_config_path(),
        help="the constants and languages to score with ($LANGID_CONFIG, else setup/config.txt)",
    )
    parser.add_argument("--gold", type=Path, help="a gold sidecar (file,page_num,line_num,gold_categ): only its lines")
    parser.add_argument("--workers", type=int, default=1, help="CSVs scored in parallel (selection only)")
    parser.add_argument("--margin", type=float, default=0.05, help="S3: distance to the band edges")
    parser.add_argument("--foreign-min", type=float, default=0.85, help="S4: FastText confidence")
    parser.add_argument("--limit-docs", type=int, help="only the first N documents")
    decide = parser.add_argument_group("the decision run (--decide)")
    decide.add_argument("--decide", action="store_true", help="ask the decision model; write the answers")
    decide.add_argument("--tags-only", action="store_true", help="only the lines tagged S1–S5")
    decide.add_argument("--sample-rate", type=float, help="a reproducible share of the selected lines (0–1)")
    decide.add_argument("--seed", type=int, default=420)
    decide.add_argument("--accept-at", type=float, help="the table's category lane threshold (set on dev)")
    decide.add_argument("--review-below", type=float, help="the table's category lane threshold (set on dev)")
    decide.add_argument("--resume", action="store_true", help="continue --out-dir, asking only missing documents")
    decide.add_argument("--url", default=os.environ.get("DECISION_MODEL_URL"), help="($DECISION_MODEL_URL)")
    decide.add_argument("--model", default=os.environ.get("DECISION_MODEL_NAME"), help="($DECISION_MODEL_NAME)")
    decide.add_argument("--model-revision", default="", help="the served build or HF revision, for the paradata")
    decide.add_argument("--served-on", choices=SERVED_ON, help="where the lines go (default: local for a loopback URL)")
    decide.add_argument("--timeout", type=float, default=_env_float("DECISION_TIMEOUT_S", 60.0))
    decide.add_argument("--retries", type=int, default=2)
    decide.add_argument("--no-proxy", action="store_true")
    return parser


def selection(args: argparse.Namespace) -> Dict[str, str]:
    """The selection rule and its statement, for the paradata ``parameters``: a line without an
    answer was not selected."""
    if args.gold:
        rule, statement = "gold", "the lines of the gold sidecar"
    else:
        rule, statement = "all", "every line the rules scored"
    statement += "; a line the pre-filter settled (Empty, Non-text) and a block scored as one unit are not asked"
    if getattr(args, "tags_only", False):
        rule, statement = f"{rule}+tags", statement + "; only the lines tagged S1–S5"
    if getattr(args, "sample_rate", None) is not None:
        rule = f"{rule}+sample"
        statement += f"; a share of {args.sample_rate} of them, by a hash of seed {args.seed} and the line's key"
    statement += (
        "; the category is asked of the lines tagged S1–S5 only; a line without an answer was not selected, or "
        "its document failed and is listed among the skipped files"
    )
    return {"rule": rule, "statement": statement}


def _paradata(
    args: argparse.Namespace, mode: str, inputs: Sequence[Path], config: Dict[str, Any], service_models: bool
):
    """The run's paradata: *config* holds what shaped the output (atrium-project#84 decision 1); the
    inputs, the constants file and the gold are ``inputs`` by file name and SHA-512. With
    *service_models*, the records' lines were scored again with the service's FastText and perplexity
    models: the perplexity model is a setting, as ``classify_TEXT.py`` records it (``model_name``),
    and both are listed as components."""
    from atrium_paradata import ParadataLogger, name_only  # noqa: PLC0415
    from document_hook import PROGRAM_NAME  # noqa: PLC0415

    if service_models:
        from service.text_inference import ppl_model_name  # noqa: PLC0415

        config = {**config, "model_name": name_only(ppl_model_name(), local_only=True)}
    paradata = ParadataLogger(
        program=PROGRAM_NAME,
        config={"mode": mode, **config},
        paradata_dir=str(args.out_dir / "paradata"),
        output_types=["jsonl"] if mode == "decide_lines" else ["csv"],
        config_dir=str(_ROOT / "setup"),
    )
    paradata.set_parameter("selection", selection(args))
    paradata.set_parameter("margin", args.margin)
    paradata.set_parameter("foreign_min", args.foreign_min)
    paradata.add_input_files(args.config, *inputs)
    if args.gold:
        paradata.add_input_files(args.gold)
    if service_models:
        # A record's lines are scored again with the service's models (record_lines()).
        from service.text_inference import text_manager  # noqa: PLC0415

        paradata.log_component("fasttext")
        paradata.log_component(text_manager.ppl_component())
    return paradata


def main(argv: Optional[Sequence[str]] = None, model_inputs: Optional[ModelInputs] = None) -> int:
    """Write the question sets, tag the lines, or (``--decide``) ask the model; returns the exit status.
    *model_inputs* stands in for the service's models on ``--records`` (tests)."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.write_question_sets:
        for path in write_question_sets():
            print(f"wrote {path.relative_to(_ROOT)}")
        return 0
    if not (args.input or args.records) or not args.out_dir:
        parser.error("--input or --records, and --out-dir, are required (or --write-question-sets)")
    if (args.accept_at is None) != (args.review_below is None):
        parser.error("--accept-at and --review-below go together")
    # Checked before any request: decision_client.lane() refuses a --review-below above --accept-at only
    # when it meets the first answer, after the model has been called, and takes a threshold outside
    # [0, 1], where no probability lies, without a word.
    if args.accept_at is not None:
        if not (0 <= args.accept_at <= 1 and 0 <= args.review_below <= 1):
            parser.error("--accept-at and --review-below are probabilities in [0, 1]")
        if args.review_below > args.accept_at:
            parser.error("--review-below must not exceed --accept-at")
    if args.sample_rate is not None and not 0 < args.sample_rate <= 1:
        parser.error("--sample-rate is a share in (0, 1]")
    if args.records and args.workers > 1:
        parser.error("--records scores with the service's models in this process: --workers 1")
    inputs = input_files(args.records or args.input, args.recursive, records=bool(args.records))
    if args.limit_docs:
        inputs = inputs[: args.limit_docs]
    if not inputs:
        print(f"no {'record' if args.records else 'CSV'} under {args.records or args.input}", file=sys.stderr)
        return 2
    if args.decide:
        return main_decide(args, parser, inputs, model_inputs)
    paradata = _paradata(args, "select_lines", inputs, {}, bool(args.records) and model_inputs is None)
    report = run(
        inputs,
        args.out_dir,
        args.config,
        args.gold,
        args.workers,
        args.margin,
        args.foreign_min,
        progress=True,
        model_inputs=model_inputs,
    )
    for name, reason in report.get("failed", []):
        paradata.log_skip(name, reason)
    paradata.add_output_files(args.out_dir / "DOC_LINE_DECIDE_SELECT.csv", args.out_dir / "decide_lines_counts.json")
    paradata.log_success("csv", report["tagged"])
    paradata.finalize(input_total=len(inputs), processed_total=report["documents"])
    print(json.dumps({k: report[k] for k in ("documents", "scored", "drift", "tagged", "per_tag")}, indent=2))
    return 1 if report.get("failed") else 0


def main_decide(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    inputs: Sequence[Path],
    model_inputs: Optional[ModelInputs] = None,
) -> int:
    """The ``--decide`` run: ask the model, write the answers, the table, its summary and the
    paradata; returns 0, or 1 when a document failed."""
    client = dc.DecisionClient(
        args.url, args.model, timeout_s=args.timeout, retries=args.retries, use_env_proxy=not args.no_proxy
    )
    if not client.endpoint or not client.model:
        parser.error("set --url/--model (or DECISION_MODEL_URL/DECISION_MODEL_NAME)")
    # Only what shaped the answers in `config` (atrium-project#84 decision 1): the model and its
    # revision. Where it was served is this run's fact, in the summary's `this_run`.
    paradata = _paradata(
        args,
        "decide_lines",
        inputs,
        {"decision_model": args.model, "decision_revision": args.model_revision},
        bool(args.records) and model_inputs is None,
    )
    paradata.log_component("decision_model")
    paradata.set_parameter(
        "sets", [{"name": name, "version": version, "view": VIEW} for name, version in SET_VERSIONS.items()]
    )
    for key in ("tags_only", "sample_rate", "seed"):
        paradata.set_parameter(key, getattr(args, key))
    if args.accept_at is not None:
        paradata.set_parameter("lanes", {"accept_at": args.accept_at, "review_below": args.review_below})
    paradata.add_input_files(*SET_FILES.values())
    summary, outcome = run_decide(
        inputs,
        args.out_dir,
        args.config,
        client,
        args.gold,
        args.tags_only,
        args.sample_rate,
        args.seed,
        args.margin,
        args.foreign_min,
        args.accept_at,
        args.review_below,
        args.resume,
        progress=True,
        model_inputs=model_inputs,
    )
    for path, reason in outcome.failed:
        paradata.log_skip(str(path), reason)
    if outcome.counts.get("not_sampled"):
        # Explicit sampling is recorded in `limits` (atrium-project#84 §4: sampled, never trimmed).
        paradata.note_limit(
            "sample_rate",
            args.sample_rate,
            "sampled",
            outcome.counts["not_sampled"],
            f"a share of {args.sample_rate} of the selected lines was asked, drawn by a SHA-512 hash of seed "
            f"{args.seed} and each line's key; the rest were not selected",
        )
    summary["this_run"] = {"served_on": served_on(args.url, args.served_on), **run_figures(outcome)}
    summary_path = args.out_dir / "DOC_LINE_DECIDE.summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    paradata.add_output_files(*(p for p in outcome.written if p.exists()), summary_path)
    paradata.log_success("jsonl", outcome.answered)
    paradata.finalize(input_total=len(inputs), processed_total=outcome.answered + outcome.resumed)
    print(json.dumps({k: summary[k] for k in ("lines", "this_run")}, indent=2, ensure_ascii=False))
    if outcome.failed:
        print(f"{len(outcome.failed)} document(s) failed; --resume asks them again", file=sys.stderr)
    return 1 if outcome.failed else 0


if __name__ == "__main__":
    sys.exit(main())
