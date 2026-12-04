"""
service/text_inference.py
Manages the LayoutReader, FastText, and Qwen2.5-0.5B (default) perplexity models.

Classification is fully aligned with the main pipeline (classify_TEXT.py):
  - Unified penalty path : categorize_line() from text_util
  - New API fields       : word_weird, garbage_density, ldl_fuses, etc.
"""

import configparser
import json
import logging
import os
import sys
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set

# ---------------------------------------------------------------------------
# PATH SETUP
# ---------------------------------------------------------------------------
current_dir = Path(__file__).resolve().parent
project_root = current_dir.parent
if str(project_root) not in sys.path:
    sys.path.append(str(project_root))

# (12-factor XI) No basicConfig() here. This module is imported as a library by
# text_api.py and by tests; configuring the ROOT logger at import time is a
# side effect that silently overrides whatever the host application chose.
# Emit to a named logger and let the entry point decide handlers and level.
# Declared here, ahead of the imports below, so the one call that can fire at
# import time (the CRITICAL in the except branch immediately below) has a
# logger to use instead of falling back to print(). (issue #61)
logger = logging.getLogger(__name__)

try:
    from v3.helpers import boxes2inputs, parse_logits, prepare_inputs
except ImportError:
    logger.critical("'v3' folder not found in project root — layout reordering unavailable.")
    prepare_inputs = boxes2inputs = parse_logits = None  # type: ignore[assignment]

# Every limit of this service, declared once (atrium-project#53, factor III); stdlib only.
#
# Below it, the full quality-analysis toolkit from the main pipeline module.
# Unconditional on purpose: the service must never silently fall back to a
# stale secondary categoriser — a broken import has to fail loud at startup.
# extract_JSON_2_TXT's key-whitelist walk has no heavy dependencies (stdlib
# json only), so it's imported directly rather than re-implemented — unlike
# the ALTO parsing below, which is deliberately mirrored (#8) to avoid pulling
# extract_LytRdr_ALTO_2_TXT's eager torch/transformers/pandas imports into a
# module that must stay importable without ML libraries installed.
import alto_tools  # noqa: E402
import tool_limits  # noqa: E402
from atrium_limits import LimitNotes  # noqa: E402
from classify_TEXT import score_line  # noqa: E402
from document_hook import (  # noqa: E402
    content_loss_message,
    content_loss_reasons,
    not_read_limits,
    parse_origin_by_kind,
    resolve_input_origin,
)
from extract_JSON_2_TXT import page_text_lines  # noqa: E402
from page_split import json_pages  # noqa: E402

# The `lang` of a line no language was identified for; declared with the record scoring, which
# keeps it out of a record (atrium-project#72).
from record_scoring import NO_LANG  # noqa: E402
from service.utils import (  # noqa: E402
    AltoUnreadable,
    normalize_boxes,
    parse_alto_tree,
    parse_alto_xml_lines,
    post_process_text,
)

# (#31) The text-lines readers (PDF, DOCX, ODT, XLSX, PPTX, EPUB, RTF, HTML/hOCR, PAGE
# XML, TEI, CSV, Markdown, ...). Stdlib + lxml at import; pypdfium2/charset-normalizer
# load lazily and only for the uploads that need them.
from text_formats import (  # noqa: E402
    READERS,
    IngestError,
    decode_bytes,
    default_source_origin,
    load_settings,
    no_text_message,
    read_document_isolated,
    shape_lines,
    text_to_pages,
)
from text_util import (  # noqa: E402
    DEFAULT_EXPECTED_LANGS,
    DEFAULT_TRUSTED_FOREIGN_LANGS,
    PPL_FAILED,
    _lang_base,
    calculate_perplexity_batch,
    detect_strange_symbols,
    join_hyphenated_lines,
    merge_split_words,
    pre_filter_line,
)

# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------
MODEL_DIR = Path(os.getenv("MODEL_DIR", str(project_root / "models")))
FASTTEXT_MODEL_PATH = MODEL_DIR / "lid.176.bin"

# LayoutReader chunk sizes (#8): same defaults as extract_LytRdr_ALTO_2_TXT's
# [EXTRACT] LR_CHUNK_SIZE/LR_MIN_CHUNK_SIZE, environment settings here. Limits since
# atrium-project#53 (tool_limits.py, read per page); these names are their values at
# import, kept for the callers and tests that read them.
LR_CHUNK_SIZE = tool_limits.LR_CHUNK_SIZE.get()
LR_MIN_CHUNK_SIZE = tool_limits.LR_MIN_CHUNK_SIZE.get()

# (#31) Lines per perplexity forward pass: calculate_perplexity_batch pads one batch to
# its longest line, so a 500-page PDF must not be one batch. A limit since atrium-project#53
# (PPL_BATCH_LINES), applied to EVERY path — the ALTO, JSON and text paths used to score a
# whole file in one batch, where any failure scored every line 99999. Its default is 32
# since 2026-10-15, below the batch pipeline's [CLASSIFY].BATCH_SIZE (128), so the service
# fits a GPU it shares (tool_limits.py). This name is its value at import.
DOCUMENT_BATCH_LINES = tool_limits.PPL_BATCH_LINES.get()


def reader_components(kind: str, flags: Optional[Iterable[str]]) -> Set[str]:
    """The `setup/para_config.txt` components a reader used for one input: `pypdfium2` for a
    PDF, `charset_normalizer` when the encoding had to be detected.

    The same rule the text-lines batch method applies (text_split.py), so an API run records
    the same licences as a CLI run of the same file (atrium-project#6, #72): before, only the
    CLI logged them.
    """
    used: Set[str] = set()
    if kind == "pdf":
        used.add("pypdfium2")
    if "encoding_detected" in (flags or ()):
        used.add("charset_normalizer")
    return used


def ppl_model_name() -> str:
    """The perplexity model: ``GPT2_MODEL_NAME``, else ``[CLASSIFY] MODEL_NAME`` of the config the batch's
    ``classify_TEXT.py`` reads (``LANGID_CONFIG``, else ``setup/config.txt``), else Qwen/Qwen2.5-0.5B.

    The service read the environment only, so a model set in config.txt reached the batch and not the
    service, and the two scored the same lines with different models (atrium-project#72).
    """
    configured = os.getenv("GPT2_MODEL_NAME", "").strip()
    if configured:
        return configured
    cfg = configparser.ConfigParser(inline_comment_prefixes=None)
    cfg.read(os.getenv("LANGID_CONFIG", str(project_root / "setup" / "config.txt")), encoding="utf-8")
    return cfg.get("CLASSIFY", "MODEL_NAME", fallback="").strip() or "Qwen/Qwen2.5-0.5B"


class TextModelManager:
    def __init__(self) -> None:
        self.device = "cpu"  # Initialized here, updated properly in load_models
        self.layout_model: Optional[Any] = None
        self.ft_model: Optional[Any] = None
        self.ppl_model: Optional[Any] = None
        self.ppl_tokenizer: Optional[Any] = None
        self._models_loaded = False
        # One GPU forward pass at a time in this process. Every request runs in its own thread
        # (asyncio.to_thread), and the memory a perplexity batch or a LayoutReader window needs
        # is sized for ONE of them (PPL_BATCH_LINES: 9.5 GB at 32 lines on a card shared with
        # page-classification): two at once double the peak and run the card out of memory.
        # Requests queue on it batch by batch; the CPU work (FastText, signals) stays parallel.
        # The same lock covers the perplexity tokenizer, whose fast backend is not safe to
        # call from two threads with different padding settings (_note_perplexity).
        self._gpu_lock = threading.Lock()
        # Which perplexity model scores the lines (ppl_model_name: GPT2_MODEL_NAME, else the config's
        # [CLASSIFY] MODEL_NAME, as the batch reads it; Qwen2.5-0.5B by default).
        self.ppl_model_name = ppl_model_name()

    def load_models(self, layout: bool = True) -> None:
        """Load all models synchronously; raise RuntimeError on failure.

        `layout=False` leaves LayoutReader out: only the ALTO path uses it, and score_record.py,
        which scores a record's lines as they are, has no use for it (atrium-project#72).
        """
        if self._models_loaded:
            return

        import torch

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info("Loading Text Processing Models on %s …", self.device)

        try:
            # LAZY LOAD heavy ML libraries strictly inside this method
            import fasttext
            from transformers import (
                AutoModelForCausalLM,
                AutoTokenizer,
                LayoutLMv3ForTokenClassification,
            )

            # 1. LayoutReader (LayoutLMv3)
            if layout:
                layout_model_path = os.getenv("LAYOUT_MODEL_PATH", "hantian/layoutreader")
                self.layout_model = LayoutLMv3ForTokenClassification.from_pretrained(layout_model_path)
                self.layout_model.to(self.device)
                self.layout_model.eval()

            # 2. FastText language identification
            self.ft_model = fasttext.load_model(str(FASTTEXT_MODEL_PATH))

            # 3. Perplexity model (ppl_model_name: GPT2_MODEL_NAME, else [CLASSIFY] MODEL_NAME, else
            #    Qwen2.5-0.5B; e.g. distilgpt2 for English-only collections).
            #    Loaded in full precision and moved explicitly to a single device (no 4-bit
            #    bitsandbytes / device_map="auto", which placed layers non-deterministically).
            gpt2_path = ppl_model_name()
            self.ppl_model_name = gpt2_path
            self.ppl_tokenizer = AutoTokenizer.from_pretrained(gpt2_path)
            self.ppl_tokenizer.pad_token = self.ppl_tokenizer.eos_token

            ppl_dtype = "auto" if self.device == "cuda" else torch.float32
            self.ppl_model = AutoModelForCausalLM.from_pretrained(gpt2_path, dtype=ppl_dtype)
            self.ppl_model.to(self.device)

            self.ppl_model.eval()
            tool_limits.set_ppl_max_tokens(self.ppl_max_tokens())

            self._models_loaded = True
            logger.info("All models loaded successfully.")

        except Exception as exc:
            logger.error("Critical error loading models: %s", exc)
            self._models_loaded = False
            raise RuntimeError(f"Failed to load core text-processing models: {exc}") from exc

    def ppl_component(self) -> str:
        """The `setup/para_config.txt` component of the perplexity model, as classify_TEXT.py names it."""
        return "distilgpt2" if "distilgpt2" in self.ppl_model_name.lower() else "qwen2.5_0.5b"

    def ppl_max_tokens(self) -> Optional[int]:
        """Tokens of one line the perplexity model reads — exactly the window
        text_util.calculate_perplexity_batch truncates at."""
        config = getattr(self.ppl_model, "config", None)
        if config is None:
            return None
        return getattr(config, "max_position_embeddings", getattr(config, "n_positions", 1024))

    def _classify_lines(self, lines: List[str], notes: Optional[LimitNotes] = None) -> List[Dict[str, Any]]:
        """Score and categorise a list of already-split text lines.

        Shared by process_text_file / process_json / process_alto so all three
        formats classify identically once they've each produced an ordered
        list of lines. It is the batch pipeline's per-line procedure
        (classify_TEXT.process_document): the CPU pre-filter first, which answers
        `Empty` / `Non-text` on its own (no language identification, no model call) and
        repairs the OCR digit/letter confusions of the rest, then batched perplexity and
        the shared scorer on the repaired text. One entry per line, in order.

        Perplexity is batched (#8), mirroring how classify_TEXT.py favours batched GPU
        perplexity over a per-line model call — in batches of PPL_BATCH_LINES
        (atrium-project#53), so one file is never one padded batch.

        With *notes*, records a line the perplexity model read only in part
        (``ppl_max_tokens``, ``trimmed``) and a line it could not score at all
        (``ppl_batch_lines``, ``skipped``: it carries perplexity 99999).
        """
        if not lines:
            return []

        prepared = [pre_filter_line(line) for line in lines]
        to_score = [clean for category, clean in prepared if category == "Process"]

        batch = tool_limits.PPL_BATCH_LINES.get()
        ppls: List[float] = []
        for start in range(0, len(to_score), batch):
            chunk = to_score[start : start + batch]
            with self._gpu_lock:
                scores = calculate_perplexity_batch(chunk, self.ppl_model, self.ppl_tokenizer, self.device)
                if notes is not None:
                    self._note_perplexity(chunk, scores, notes)
            ppls.extend(scores)

        scored = iter(ppls)
        cleaned_lines: List[Dict[str, Any]] = []
        for line_num, (raw, (category, clean)) in enumerate(zip(lines, prepared, strict=True), start=1):
            if category == "Process":
                entry = _classify_line(
                    clean,
                    next(scored),
                    ft_model=self.ft_model,
                    ppl_model=self.ppl_model,
                    tokenizer=self.ppl_tokenizer,
                    device=self.device,
                    original_text=raw,
                )
            else:
                entry = _fast_track_entry(clean, category)
            entry["line_num"] = line_num
            cleaned_lines.append(entry)
        return cleaned_lines

    def classify_line_texts(self, lines: List[str], notes: Optional[LimitNotes] = None) -> List[Dict[str, Any]]:
        """Score lines EXACTLY as given: one entry per line, in order (`POST /score_record`).

        No reading, splitting, wrapping or reordering — the lines are another tool's record rows
        (a born-digital record's, atrium-digital-convert#4 W3), and each answer has to map back
        onto its row. The scoring itself is the shared path every format uses
        (``_classify_lines``: batched perplexity, then the unified penalty categoriser), so a
        line scores the same here as in a text upload. Blank lines are the caller's to leave
        out; ``line_num`` is the 1-based position in `lines`.
        """
        return self._classify_lines(list(lines), notes)

    def _note_perplexity(self, chunk: List[str], scores: List[float], notes: LimitNotes) -> None:
        failed = sum(1 for score in scores if score == PPL_FAILED)
        if failed:
            notes.note(
                tool_limits.PPL_BATCH_LINES,
                "skipped",
                failed,
                "line(s) whose perplexity could not be computed (out of memory even on their own, or another "
                "error) were scored 99999 (worst quality)",
            )
        window = self.ppl_max_tokens()
        if not window or self.ppl_tokenizer is None:
            return
        # A token is at least one byte here, so only a line longer than the window in
        # bytes can be over it in tokens; only those are tokenised a second time.
        long_lines = [
            line
            for line, score in zip(chunk, scores, strict=True)
            if score != PPL_FAILED and len(line.encode("utf-8")) > window
        ]
        try:
            cut = sum(1 for line in long_lines if len(self.ppl_tokenizer(line)["input_ids"]) > window)
        except Exception as exc:
            # The tokenizer cannot say whether these lines fit, so each may have been scored on its start
            # only. Not knowing is not a pass (D13, atrium-project#84): the lines count as cut, and the
            # note fails the request as a cut one would.
            if long_lines:
                notes.note(
                    "ppl_max_tokens",
                    "trimmed",
                    len(long_lines),
                    f"line(s) longer in bytes than the perplexity model's {window}-token window could not be "
                    f"checked against it ({type(exc).__name__}: {exc}); each may have been scored on its start",
                    value=window,
                )
            return
        if cut:
            notes.note(
                "ppl_max_tokens",
                "trimmed",
                cut,
                f"line(s) longer than the perplexity model's {window}-token window were scored on their start",
                value=window,
            )

    def process_text_file(
        self, path: str, notes: Optional[LimitNotes] = None, components: Optional[Set[str]] = None
    ) -> Dict[str, Any]:
        """Classify a plain-text upload, one entry per line.

        (#31 Phase 4) Decoded and shaped like the batch text-lines path: any common
        encoding (cp1250 first), lines normalized and wrapped at MAX_LINE_CHARS, blank
        lines kept or dropped by [TEXT_INGEST].KEEP_BLANK_LINES (:func:`shaped_page`). It
        used to be read as UTF-8 only, so a legacy-encoded upload failed with a 500.
        Raises text_formats.IngestError for bytes that are not text. `components`, when
        given, receives the licensed reader components the file needed (see
        :func:`reader_components`), for the caller's paradata.
        """
        _limits, options, _configured, _by_kind = ingest_settings()
        with open(path, "rb") as f:
            data = f.read()
        pages: List[List[str]] = [[]]
        if data:
            text, _enc, flags = decode_bytes(data, options.fallback_encodings)
            if components is not None:
                components.update(reader_components("txt", flags))
            _note_wrapped(text.splitlines(), options.max_line_chars, notes)
            # A form feed starts a page, as in the batch reader (text_formats.text_to_pages)
            # and in pdftotext's output (atrium-project#72): the service read one page "1".
            pages = [shaped_page(page, options) for page in text_to_pages(text)]
        return self._paged_result("plain_text", pages, notes)

    def _paged_result(
        self, kind: str, pages: List[List[str]], notes: Optional[LimitNotes], labels: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """`cleaned_lines` of a TXT or JSON upload, page by page.

        One page: as before, the lines without a `page` (the `page` form field names it). Several
        (form feeds, a paged JSON): each entry carries `page`, `line_num` restarts per page as on
        the batch path, and `pages` lists them.
        """
        if len(pages) <= 1:
            lines = merged_lines(pages[0] if pages else [])
            return {"type": kind, "cleaned_lines": self._classify_lines(lines, notes)}
        labels = labels or [str(n) for n in range(1, len(pages) + 1)]
        cleaned: List[Dict[str, Any]] = []
        summary: List[Dict[str, Any]] = []
        for label, lines in zip(labels, pages, strict=True):
            entries = self._classify_lines(merged_lines(lines), notes)
            for entry in entries:
                entry["page"] = label
            cleaned.extend(entries)
            # The fields a document upload's `pages[]` entry has; a text or JSON page has no label,
            # text layer or OCR verdict of its own.
            summary.append(
                {"page": label, "page_label": None, "lines": len(entries), "text_layer": None, "needs_ocr_reason": None}
            )
        return {"type": kind, "pages": summary, "cleaned_lines": cleaned}

    def process_document(
        self,
        path: str,
        kind: Optional[str] = None,
        notes: Optional[LimitNotes] = None,
        components: Optional[Set[str]] = None,
    ) -> Dict[str, Any]:
        """Classify any other text-bearing upload (#31): PDF, DOCX, ODT, XLSX, PPTX, ...

        Reads the file with the same text_formats readers and the same line shaping
        (shaped_page: blank lines by the config, long lines wrapped) as the text-lines batch
        method, so one file yields the same lines through either path. Pages are kept:
        every entry carries `page` (1-based index, the batch path's page id) and
        `page_label` (the source's own label), and `line_num` restarts per page like
        DOC_LINE_CATEG's. Raises text_formats.IngestError for unreadable input, and
        `no_text` for a document without a single text line (a scan with no text layer).
        The [TEXT_INGEST] settings and the origin keys come from the config
        (ingest_settings), KEEP_BLANK_LINES included: a kept blank line is an `Empty` entry,
        numbered with the rest, as on the batch path.
        `components`, when given, receives the licensed reader components the document
        needed (:func:`reader_components`), for the caller's paradata.
        """
        limits, options, configured, by_kind = ingest_settings()
        doc = read_document_isolated(path, limits, options, kind=kind)
        if components is not None:
            components.update(reader_components(doc.kind, doc.notes))
        if doc.line_count() == 0:
            raise IngestError("no_text", no_text_message(doc))
        _note_reader_limits(doc.notes, notes)
        lost = content_loss_reasons(doc)
        if lost:
            # The command line's rule (text_split): a read that left content out fails (D13).
            raise IngestError("content_lost", content_loss_message(lost))
        cleaned: List[Dict[str, Any]] = []
        pages: List[Dict[str, Any]] = []
        batch = tool_limits.PPL_BATCH_LINES.get()
        for n, page in enumerate(doc.pages, 1):
            _note_wrapped(page.lines, options.max_line_chars, notes)
            lines = merged_lines(shaped_page(page.lines, options))
            entries: List[Dict[str, Any]] = []
            for start in range(0, len(lines), batch):
                entries.extend(self._classify_lines(lines[start : start + batch], notes))
            for line_num, entry in enumerate(entries, start=1):
                entry["line_num"] = line_num
                entry["page"] = str(n)
                entry["page_label"] = page.label
            cleaned.extend(entries)
            pages.append(
                {
                    "page": str(n),
                    "page_label": page.label,
                    "lines": len(entries),
                    "text_layer": page.text_layer,
                    "needs_ocr_reason": page.needs_ocr_reason,
                }
            )
        return {
            "type": "document",
            "format": doc.kind,
            "media_type": doc.media_type,
            "origin": resolve_input_origin(
                doc.kind, default_source_origin(doc), configured=configured, by_kind=by_kind
            ),
            "pages": pages,
            "cleaned_lines": cleaned,
        }

    def process_json(self, path: str, notes: Optional[LimitNotes] = None) -> Dict[str, Any]:
        """Classify a generic JSON OCR upload.

        Extracts ordered text lines with the same walk extract_JSON_2_TXT.py
        uses for one page of the batch pipeline (page_text_lines: TARGET_KEYS,
        each text once at line granularity), so a given file yields the same
        lines through either path, matching the pipeline's "one JSON file = one
        page" model.
        """
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        # Paged as the batch split pages it (page_split.json_pages, atrium-project#72): a
        # multi-page document is no longer read as one page.
        paged = json_pages(data)
        return self._paged_result(
            "json", [page_text_lines(doc) for _label, doc in paged], notes, labels=[label for label, _doc in paged]
        )

    def process_alto(
        self,
        path: str,
        notes: Optional[LimitNotes] = None,
        components: Optional[Set[str]] = None,
        reading_order: str = "layoutreader",
    ) -> Dict[str, Any]:
        """Classify an ALTO XML upload: parse -> reorder -> dehyphenate -> classify.

        Uses the line-level parser (parse_alto_xml_lines), not the word-level
        parse_alto_xml also exported by service/utils.py — line granularity is
        what LayoutReader reordering and per-line classification both expect
        here (#8).

        Raises ``service.utils.AltoUnreadable`` when the file is not readable as ALTO (broken
        XML, no ``<Page>``): the service answers it with 422. An ALTO page without text is not
        an error; it returns ``cleaned_lines: []``. `components`, when given, receives
        ``layoutlmv3`` when LayoutReader ordered the page (its outputs carry CC BY-NC-SA 4.0,
        as the batch method logs it), for the caller's paradata.

        `reading_order="alto"` reads the page as the batch `--method alto-tools` does
        (atrium-project#72): the ALTO's own reading order, a blank line before each `<TextBlock>`,
        a hyphenated line joined to the next (:func:`alto_tools_text`), and no LayoutReader, so no
        CC BY-NC-SA component is used.
        """
        # strict: an upload that is not ALTO raises AltoUnreadable (the service's 422), and a page
        # that merely has no text still comes back as an empty result.
        lines, boxes, (page_w, page_h) = parse_alto_xml_lines(path, strict=True)
        if not lines:
            return {"type": "alto_xml", "cleaned_lines": []}

        if reading_order == "alto":
            lines = alto_tools_text(path).splitlines()
            return {"type": "alto_xml", "cleaned_lines": self._classify_lines(merged_lines(lines), notes)}

        norm_boxes = normalize_boxes(boxes, page_w, page_h)

        if boxes2inputs is not None and self.layout_model is not None:
            if components is not None:
                components.add("layoutlmv3")
            with self._gpu_lock:
                ordered_lines, ordered_boxes = _run_layout_reader(
                    lines, norm_boxes, self.layout_model, self.device, notes=notes
                )
        else:
            # LayoutReader was asked for (reading_order=layoutreader) and cannot run here: the
            # request fails (501 `dependency_missing`) rather than answering in the ALTO order under
            # a `reading_order: layoutreader` parameter (atrium-project#84). reading_order=alto is
            # the order this deployment can give.
            raise IngestError(
                "dependency_missing",
                "LayoutReader (v3.helpers and its model) is not available in this deployment; "
                "send reading_order=alto for the ALTO order",
            )

        full_text = post_process_text(ordered_lines, ordered_boxes)

        # Reconstruct hyphen-split words and classify line by line, carrying
        # the split-suffix state across lines exactly like classify_TEXT.py's
        # per-page loop (so a word split across a line break isn't duplicated
        # or left broken). The blank lines post_process_text put at a paragraph
        # break stay, as in the page text the batch classifies: each is an `Empty`
        # entry and counts in `line_num` (atrium-project#72).
        resolved_lines = [text.strip() for text in merged_lines(full_text.splitlines())]

        return {"type": "alto_xml", "cleaned_lines": self._classify_lines(resolved_lines, notes)}


def upload_page_count(task_type: str, path: str) -> int:
    """How many pages a text or JSON upload has, as `process_text_file` / `process_json` page it,
    without any model: so a request that names one `page` for several is refused before inference.
    An upload that does not decode or parse counts as one page; the reader then reports it."""
    try:
        if task_type == "json":
            with open(path, "r", encoding="utf-8") as f:
                return len(json_pages(json.load(f)))
        if task_type == "text":
            _limits, options, _configured, _by_kind = ingest_settings()
            with open(path, "rb") as f:
                text, _enc, _flags = decode_bytes(f.read(), options.fallback_encodings)
            return len(text_to_pages(text))
    except (OSError, ValueError, IngestError):
        return 1
    return 1


def alto_tools_text(path: str) -> str:
    """The page text `--method alto-tools` writes for classify_TEXT.py (extract_ALTO_2_TXT.py): the
    vendored alto-tools extraction, over the tree of the service's hardened parser, its hyphenated
    lines joined (text_util.join_hyphenated_lines). Raises AltoUnreadable where the batch skips the
    page: an ALTO namespace alto-tools does not know, or a reading order it cannot follow."""
    tree = parse_alto_tree(path)
    tag = tree.getroot().tag
    xmlns = tag[1:].split("}")[0] if tag.startswith("{") else ""
    if xmlns not in alto_tools.ALTO_NAMESPACES.values():
        raise AltoUnreadable(f"alto-tools does not read its namespace ({xmlns or 'none'})")
    try:
        text = alto_tools.alto_text(tree, xmlns)
    except Exception as e:  # AltoToolsError, or an element upstream fails on too
        raise AltoUnreadable(f"alto-tools cannot read it ({e})") from e
    return join_hyphenated_lines(text)


def shaped_page(lines: Iterable[str], options) -> List[str]:
    """One page's lines as extract_TEXT_2_TXT.py writes them for classify_TEXT.py: normalized, wrapped
    at MAX_LINE_CHARS, blank lines kept only with KEEP_BLANK_LINES (text_formats.shape_lines), and none
    at the end, where the batch page file cannot hold one (atrium-project#72)."""
    lines = shape_lines(lines, options.max_line_chars, keep_blank=options.keep_blank_lines)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def merged_lines(lines: List[str]) -> List[str]:
    """The lines with the words split across their ends joined back (text_util.merge_split_words,
    the batch pipeline's procedure), one per line: a line left empty stays, and the pre-filter
    answers it `Empty`, as on the batch path."""
    return [text for text, _ws, _we in merge_split_words(lines)]


def _note_wrapped(lines, max_chars: int, notes: Optional[LimitNotes]) -> None:
    """Record lines longer than MAX_LINE_CHARS, which shape_lines wraps (``split``)."""
    if notes is None or not max_chars:
        return
    wrapped = sum(1 for line in lines if len(line.strip()) > max_chars)
    notes.note(
        tool_limits.MAX_LINE_CHARS,
        "split",
        wrapped,
        f"line(s) longer than {max_chars} characters were wrapped and classified as several lines",
        value=max_chars,
    )


#: Reader notes (text_formats) that mean a limit shaped what was read, by the limit, the
#: effect and a sentence. The reader runs in an isolated subprocess for a PDF; its notes
#: come back in the document it returns, which is how they reach the request.
_READER_LIMIT_NOTES = {
    "page_overflow_split": (
        tool_limits.MAX_LINES_PER_PAGE,
        "split",
        "a page over MAX_LINES_PER_PAGE lines was split onto continuation pages",
    ),
    "zip_members_over_max_file_mb": (
        tool_limits.MAX_FILE_MB,
        "skipped",
        "ZIP member(s) over MAX_FILE_MB were not read",
    ),
    "sheet_repeat_capped": (
        tool_limits.ODF_REPEAT_CAP,
        "trimmed",
        "repeated spreadsheet cells or rows over the cap were read once per cap",
    ),
}


def _note_reader_limits(doc_notes, notes: Optional[LimitNotes]) -> None:
    if notes is None:
        return
    for raw in doc_notes:
        name, _, count = str(raw).partition("=")
        entry = _READER_LIMIT_NOTES.get(name)
        if entry is None:
            continue
        spec, effect, detail = entry
        notes.note(spec, effect, int(count) if count.isdigit() else 1, detail)
    # The parts the reader leaves out by design (headers and footers, attachments, ...), as the batch
    # records them (text_split.py): `sampled` notes (document_hook.NOT_READ_NOTES).
    notes.extend(not_read_limits(doc_notes))


def _run_layout_reader(lines: List[str], norm_boxes: List[List[int]], layout_model, device, notes=None):
    """Predict LayoutReader reading order for one page's lines, chunked with
    CUDA-OOM halving/retry. Mirrors extract_LytRdr_ALTO_2_TXT.extract_single_page's
    inference loop (#8), factored out as a reusable function since the service
    processes one page per request rather than a CSV of many.

    With *notes* (atrium-project#53): a page ordered in more than one window is recorded
    (``lr_chunk_size``, ``split``), and a page left in document order because even the
    smallest window ran out of memory (``lr_min_chunk_size``, ``skipped``) — that fallback
    used to be a log line only.
    """
    import torch

    full_ordered_lines: List[str] = []
    full_ordered_boxes: List[List[int]] = []

    chunk_size = tool_limits.LR_CHUNK_SIZE.get()
    min_chunk_size = tool_limits.LR_MIN_CHUNK_SIZE.get()
    if notes is not None and len(lines) > chunk_size:
        notes.note(
            tool_limits.LR_CHUNK_SIZE,
            "split",
            1,
            f"a page of {len(lines)} lines was ordered in windows of {chunk_size} lines",
        )
    i = 0
    while i < len(lines):
        chunk_lines = lines[i : i + chunk_size]
        chunk_boxes = norm_boxes[i : i + chunk_size]
        if not chunk_lines:
            i += chunk_size
            continue

        try:
            inputs = boxes2inputs(chunk_boxes)
            inputs = prepare_inputs(inputs, layout_model)
            for k, v in inputs.items():
                if isinstance(v, torch.Tensor):
                    inputs[k] = v.to(device)

            with torch.no_grad():
                logits = layout_model(**inputs).logits.cpu().squeeze(0)

            order_indices = parse_logits(logits, len(chunk_boxes))
            full_ordered_lines.extend([chunk_lines[idx] for idx in order_indices])
            full_ordered_boxes.extend([chunk_boxes[idx] for idx in order_indices])
            i += chunk_size

        except (torch.cuda.OutOfMemoryError, RuntimeError) as e:
            is_oom = isinstance(e, torch.cuda.OutOfMemoryError) or (
                isinstance(e, RuntimeError) and "memory" in str(e).lower()
            )
            if not is_oom:
                raise
            torch.cuda.empty_cache()
            chunk_size = chunk_size // 2
            if chunk_size < min_chunk_size:
                logger.error("LayoutReader OOM even at minimum chunk size; falling back to document order.")
                if notes is not None:
                    notes.note(
                        tool_limits.LR_MIN_CHUNK_SIZE,
                        "skipped",
                        1,
                        "a page's reading order was left as in the document: LayoutReader ran out of memory",
                    )
                return lines, norm_boxes
            logger.warning("LayoutReader OOM: retrying at i=%d with chunk_size=%d.", i, chunk_size)

    return full_ordered_lines, full_ordered_boxes


# ---------------------------------------------------------------------------
# Helper: classify one line (mirrors process_and_write_batch in classify_TEXT)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def ingest_settings():
    """(limits, options, SOURCE_ORIGIN, SOURCE_ORIGIN_BY_KIND) for /process uploads (#31 Phase 4).

    The same [TEXT_INGEST] and [DOCUMENT] keys the batch text-lines stages read, from
    the same config (LANGID_CONFIG), read once — so an upload and a batch run of one
    file yield the same lines. The DOCUMENT_SOURCE_ORIGIN env var is a batch-run knob
    and is not read here. Raises ValueError, naming the key, for a malformed value.
    """
    cfg = configparser.ConfigParser(inline_comment_prefixes=None)
    cfg.read(os.getenv("LANGID_CONFIG", str(project_root / "setup" / "config.txt")), encoding="utf-8")
    limits, options = load_settings(cfg)  # applies the ATRIUM_TEXT_INGEST_* overrides (#53)
    configured = cfg.get("DOCUMENT", "SOURCE_ORIGIN", fallback="").strip()
    by_kind = parse_origin_by_kind(cfg.get("DOCUMENT", "SOURCE_ORIGIN_BY_KIND", fallback=""), READERS)
    return limits, options, configured, by_kind


@lru_cache(maxsize=1)
def _lang_config() -> "tuple[list[str], frozenset]":
    """Resolve EXPECTED_LANGS / TRUSTED_FOREIGN_LANGS like the batch pipeline.

    The service previously had no language configuration at all, which is why
    it skipped the remap and the trust tiers entirely. It reads the same
    ``setup/config.txt`` the pipeline does so the two agree on which languages
    are expected, merely trusted, or unknown.
    """
    config = configparser.ConfigParser()
    config.read(os.getenv("LANGID_CONFIG", str(project_root / "setup" / "config.txt")), encoding="utf-8")
    expected = [
        s.strip()
        for s in config.get("CLASSIFY", "EXPECTED_LANGS", fallback=DEFAULT_EXPECTED_LANGS).split(",")
        if s.strip()
    ]
    trusted = [
        s.strip()
        for s in config.get("CLASSIFY", "TRUSTED_FOREIGN_LANGS", fallback=DEFAULT_TRUSTED_FOREIGN_LANGS).split(",")
        if s.strip()
    ]
    known_bases = frozenset(_lang_base(code) for code in (trusted + expected))
    return expected, known_bases


def _fast_track_entry(text: str, category: str) -> Dict[str, Any]:
    """The answer for a line the CPU pre-filter settled (`Empty` / `Non-text`).

    The values the batch pipeline writes for such a line (classify_TEXT._fast_track_row): the
    pre-filter's own category, quality score 0.0, no language (`NO_LANG`), no model signal.
    No FastText call and no perplexity were spent on it.
    """
    return {
        "text": text,
        "lang": NO_LANG,
        "lang_score": 0.0,
        "original_lang": NO_LANG,
        "orig_lang_score": 0.0,
        "perplexity": 0.0,
        "garbage_density": 0.0,
        "sym_count": 0,
        "upper_count": 0,
        "repeated_count": 0,
        "ldl_fuses": 0,
        "gibberish": 0,
        "word_weird": 0.0,
        "quality_score": 0.0,
        "category": category,
    }


def _classify_line(
    text: str,
    ppl: float,
    *,
    ft_model,
    ppl_model,
    tokenizer,
    device: str,
    original_text: Optional[str] = None,
) -> Dict[str, Any]:
    """Classify a single line through the pipeline's own scoring step.

    This used to hand-roll its own signal assembly, and it drifted: it never
    applied ``remap_lang`` or the two-tier trust scaling, never applied
    ``SHORT_PPL_CAP`` to one- and two-token lines, and never passed
    ``orig_lang_score`` to ``categorize_line`` at all -- so that argument sat at
    its 1.0 default and silently disabled three Trash routes the batch pipeline
    relies on (``rule_hard_sweep``, ``rule_extreme_ppl``, ``rule_wqx_rot``). The
    API could therefore return a different category than the pipeline for the
    same line.

    It now calls ``classify_TEXT.score_line``, the single scoring step shared
    with the batch pipeline and the offline re-scorer.

    ``text`` is the line the pre-filter left (OCR digit/letter repairs applied) and
    ``original_text`` the line as submitted, as in the batch pipeline: garbage density and
    the vowel ratio are measured on the original so a repair can never hide noise. A caller
    without a pre-filter step passes ``text`` alone, and it serves as both.
    """
    # 1. Language identification (unchanged: raw FastText prediction)
    labels, scores = ft_model.predict([text.lower()], k=1)
    original_lang = labels[0][0].replace("__label__", "")
    original_lang_score = float(scores[0][0])

    expected_langs, known_bases = _lang_config()

    # 2-5. The ONE scoring step, shared with classify_TEXT / recategorize_from_csv.
    sig = score_line(
        text_content=text,
        original_text=text if original_text is None else original_text,
        original_lang=original_lang,
        original_lang_score=original_lang_score,
        perplexity=ppl,
        known_lang_bases=known_bases,
        expected_langs=expected_langs,
    )

    # detect_strange_symbols is service-only (reported, never scored).
    sym_count = detect_strange_symbols(text)

    return {
        "text": text,
        "lang": sig["lang"],
        "lang_score": round(sig["lang_score"], 4),
        "original_lang": original_lang,
        "orig_lang_score": round(original_lang_score, 4),
        "perplexity": round(sig["perplex"], 2),
        "garbage_density": round(sig["garbage_density"], 4),
        "sym_count": sym_count,
        "upper_count": sig["upper"],
        "repeated_count": sig["repeated"],
        "ldl_fuses": sig["ldl_fuses"],
        "gibberish": sig["gibberish"],
        "word_weird": round(sig["word_weird"], 4),
        "quality_score": round(sig["quality_score"], 4),
        "category": sig["categ"],
    }


# Module-level singleton used by text_api.py
text_manager = TextModelManager()
