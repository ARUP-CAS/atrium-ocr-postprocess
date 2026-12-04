"""tests/test_build_record.py — the record builder: `docproc.py`, `build_record.py`, `POST /build_record`.

Since ARÚP's output contract of 12 November 2026 (atrium-project#84 §1, D20) ocr-postprocess builds
every record from the stored docproc (`atr/docproc-json`), whichever producer wrote it. The fixtures
under `tests/fixtures/docproc/` are:

* `scan.atr.docproc.json`: hand-written in the ATR's shape (#84 comment 1; valid against the actual
  schema): blocks with `content` and a box, no block `lines[]`, a table with a `cellGrid`, a figure,
  and a third page routed `empty`;
* `tables.atr.docproc.json`: hand-written the same way (#14): two pages, each with text blocks and a
  table without a `cellGrid`, given as HTML on page 1 (on one line) and as a pipe table on page 2,
  whose blocks are listed out of reading order;
* `columns.atr.docproc.json`: hand-written the same way (#14 task 6): a two-column page and a running header
  and footer on both pages, the blocks listed out of reading order (the right column first, the footer
  before the header). It uses only what the ATR's schema already has (`readingOrder`, `header`/`footer`
  types), none of the fields tasks 1–2 wait for (atrium-project#84 Q24);
* `table.digital-convert.docproc.json`, `rich.digital-convert.docproc.json`,
  `garbled.digital-convert.docproc.json`: written by digital-convert from its fixture PDF and DOCX
  (the ATRIUM proposal schema: block `lines[]`, the page verdict). The garbled one has a page that
  needs the ATR. Since atrium-digital-convert#9 the DOCX's text sits on the pages of its LibreOffice
  rendering, in pt, with a text box the rendering does not show kept without a box;
* `sample-csv.digital-convert.docproc.json`: digital-convert's textual workflow (#9): a CSV extracted
  as it is, every row a line, no page size and no boxes.
* `mixed.digital-convert.docproc.json` and `mixed.atr.docproc.json`: a mixed document's two docprocs
  (H6), hand-written; the merge itself is tested in `tests/test_docproc_merge.py`.

The classifier is a stub, so no model is loaded.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import atrium_openapi
import atrium_rocrate
import build_record
from atrium_document import validate_document
from atrium_paradata import ParadataLogger
from docproc import DocprocError, read_docproc
from service.text_api import app

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "docproc"
_SPEC = atrium_openapi.load(Path(__file__).resolve().parent.parent / "service" / "openapi.json")
SEED = {
    "doc_id": "C-202000543A-DT-27",
    "source": {"sha512": "a" * 128, "filename": "C-202000543A-DT-27.pdf", "media_type": "application/pdf"},
}
client = TestClient(app)


def _docproc(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.docproc.json").read_text(encoding="utf-8"))


def _bytes(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def _classify(texts, notes=None):
    """Clear for a line with a capital letter at its start, Trash otherwise: deterministic."""
    return [
        {"category": "Clear", "quality_score": 0.9, "lang": "ces"}
        if text[:1].isupper()
        else {"category": "Trash", "quality_score": 0.1, "lang": "ces"}
        for text in texts
    ]


# ── the reader ─────────────────────────────────────────────────────────────────────────────────


def test_the_atrs_docproc_is_read_block_by_block():
    document = read_docproc(_docproc("scan.atr"))
    assert (document.text_source, document.origin, document.language, document.page_count) == ("atr", "atr", "cs", 3)
    page = document.pages[1]
    assert [(line.block, line.text) for line in page.lines] == [
        ("p1-b0", "Zpráva o archeologickém výzkumu"),  # one line: no line break (rule 5)
        ("p1-b1", "Sonda S1 byla vyhloubena u severní hradby."),
        ("p1-b1", "V hloubce 40 cm se objevila kulturní vrstva."),
        ("p1-b3", "Sonda\tNálezy"),  # a table: one line per cellGrid row
        ("p1-b3", "S1\tkeramika"),
    ], "the figure gives no line"
    assert {line.bbox_precision for line in page.lines} == {"derived"}, "every box is its block's"
    assert page.lines[1].bbox == [72.0, 100.0, 520.0, 140.0]
    assert 3 not in document.pages and document.routes[3] == "empty"


def test_digital_converts_docproc_keeps_its_measured_line_boxes():
    document = read_docproc(_docproc("table.digital-convert"))
    assert (document.text_source, document.origin) == ("text-layer", "digital")
    lines = document.pages[1].lines
    assert [(line.block, line.bbox_precision) for line in lines] == [
        ("p1-b0", "measured"),
        ("p1-b1", "derived"),
        ("p1-b1", "derived"),
        ("p1-b2", "measured"),
    ]
    assert lines[1].text == "Vrstva\tMocnost\tNalezy"


def test_a_flow_document_has_lines_without_boxes():
    """A text-only input (digital-convert#9): its text is the file's own, without geometry."""
    document = read_docproc(_docproc("sample-csv.digital-convert"))
    assert (document.text_source, document.origin, document.page_count) == ("text-layer", "digital", 1)
    lines = [line for page in document.pages.values() for line in page.lines]
    assert lines and all(line.bbox is None and line.bbox_precision == "absent" for line in lines)
    assert lines[0].text == "id\ttext\tdatace\tpoznamka", "every column, the header row included"
    assert document.pages[1].width is None


def test_an_office_documents_lines_have_the_boxes_of_its_rendering():
    """digital-convert#9: a DOCX's native text placed on its rendered pages, in pt."""
    document = read_docproc(_docproc("rich.digital-convert"))
    assert (document.text_source, document.origin, document.page_count) == ("text-layer", "digital", 3)
    assert all(page.width and page.height for page in document.pages.values())
    precision = {line.text: line.bbox_precision for page in document.pages.values() for line in page.lines}
    assert precision["Nalezena bronzová spona, viz katalog."] == "measured"
    assert precision["Poznámka v rámečku."] == "absent", "a text box the rendering does not show"


@pytest.mark.parametrize("source_format", ["txt", "csv", "tsv", "json"])
def test_the_text_only_inputs_are_born_digital(source_format):
    data = _docproc("sample-csv.digital-convert")
    data["sourceFormat"] = source_format
    document = read_docproc(data)
    assert (document.text_source, document.origin) == ("text-layer", "digital")


def test_a_page_neither_listed_nor_routed_empty_fails_the_build():
    """H15: a page of the original missing from pages[] would make the record partial."""
    data = _docproc("scan.atr")
    data["pages"] = data["pages"][:1]
    with pytest.raises(DocprocError) as info:
        read_docproc(data)
    assert info.value.reason == "unread_pages" and "[2]" in str(info.value)


def test_a_block_whose_text_could_not_be_read_fails_the_build():
    data = _docproc("scan.atr")
    data["pages"][1]["blocks"][0]["flags"] = ["all_engines_failed"]
    with pytest.raises(DocprocError) as info:
        read_docproc(data)
    assert info.value.reason == "all_engines_failed"


@pytest.mark.parametrize("version", ["2.0", "one"])
def test_a_docproc_of_another_major_is_refused(version):
    data = _docproc("scan.atr") | {"version": version}
    with pytest.raises(DocprocError) as info:
        read_docproc(data)
    assert info.value.reason == "invalid_docproc"


@pytest.mark.parametrize(
    "value, stated",
    [
        (None, "is null"),
        ("missing", "is missing"),
        (True, "True is not an integer"),
        ("1", "'1' is not an integer"),
        (1.5, "1.5 is not an integer"),
    ],
)
def test_a_block_without_an_integer_reading_order_fails_the_build(value, stated):
    """#14: the schema requires `readingOrder` on every block. A missing one used to sort first, a
    `null` one to raise TypeError, and a bool, a string or a fraction to be read as a number."""
    data = _docproc("scan.atr")
    block = data["pages"][0]["blocks"][1]
    if value == "missing":
        del block["readingOrder"]
    else:
        block["readingOrder"] = value
    with pytest.raises(DocprocError) as info:
        read_docproc(data)
    assert info.value.reason == "invalid_docproc"
    assert f"page 1 block p1-b1: readingOrder {stated}" in str(info.value)


def test_a_whole_number_reading_order_is_its_integer():
    data = _docproc("scan.atr")
    data["pages"][0]["blocks"][1]["readingOrder"] = 1.0  # JSON Schema's integer
    assert [block.reading_order for block in read_docproc(data).pages[1].blocks] == [0, 1, 2, 3]


def test_a_table_without_a_grid_gives_one_line_per_row_of_its_html():
    """#14: an HTML table's rows, its cells joined by a tab as for a `cellGrid`: header cells, entities,
    inline tags and a `<br>` read as text; a `colspan` cell is one cell. The rows have the table's box.
    The HTML is one line, but the table has four rows: not one unit (rule 5)."""
    page = read_docproc(_docproc("tables.atr")).pages[1]
    table = [line for line in page.lines if line.block == "p1-b2"]
    assert [line.text for line in table] == [
        "Sonda\tHloubka\tNálezy",
        "S1\t40 cm\tkeramika & zvířecí kosti",
        "S2\t65 cm\tmince (2 ks)",
        "Celkem 3 druhy nálezů",
    ]
    assert {(line.bbox_precision, tuple(line.bbox), line.unit) for line in table} == {
        ("derived", (72.0, 160.0, 520.0, 260.0), None)
    }


def test_a_table_without_a_grid_gives_one_line_per_row_of_its_pipe_table():
    """#14: the separator row is dropped and an escaped pipe stays in its cell; the blocks are read in
    `readingOrder`, not in the order the page lists them."""
    page = read_docproc(_docproc("tables.atr")).pages[2]
    assert [(line.block, line.text, line.unit) for line in page.lines] == [
        ("p2-b0", "Tabulka 2 shrnuje vrstvy sondy S1.", "block"),
        ("p2-b1", "Vrstva\tMocnost", None),
        ("p2-b1", "Ornice\t30 cm", None),
        ("p2-b1", "Hlína | písek\t55 cm", None),
        ("p2-b2", "Nálezy jsou uloženy v depozitáři.", "block"),
    ]


@pytest.mark.parametrize("grid", [None, {"rows": []}, {"rows": [{"cells": [{"text": ""}]}]}])
def test_a_table_whose_grid_gives_no_row_reads_its_content_as_the_grid_would(grid):
    """scan.atr's table also gives its rows as a pipe table: without a usable grid, the same lines."""
    data = _docproc("scan.atr")
    table = data["pages"][0]["blocks"][3]
    if grid is None:
        del table["cellGrid"]
    else:
        table["cellGrid"] = grid
    lines = [line for line in read_docproc(data).pages[1].lines if line.block == "p1-b3"]
    assert [(line.text, line.bbox_precision, line.unit) for line in lines] == [
        ("Sonda\tNálezy", "derived", None),
        ("S1\tkeramika", "derived", None),
    ]


@pytest.mark.parametrize(
    "content, lines",
    [
        ("Sonda\tNálezy\nS1\tkeramika", [("Sonda\tNálezy", None), ("S1\tkeramika", None)]),
        ("Sonda S1, keramika", [("Sonda S1, keramika", "block")]),
    ],
)
def test_a_table_of_plain_lines_keeps_them(content, lines):
    data = _docproc("scan.atr")
    table = data["pages"][0]["blocks"][3]
    del table["cellGrid"]
    table["content"] = content
    read = [line for line in read_docproc(data).pages[1].lines if line.block == "p1-b3"]
    assert [(line.text, line.unit) for line in read] == lines


@pytest.mark.parametrize(
    "content",
    [
        "<table></table>",
        "<table><caption>Nálezy</caption></table>",
        "<tr>Sonda S1</tr>",
        "|---|:---:|",
    ],
)
def test_table_markup_that_gives_no_row_with_a_cell_fails_the_build(content):
    """#14: the markup would reach the record as text, or the table would vanish without a word."""
    data = _docproc("scan.atr")
    table = data["pages"][0]["blocks"][3]
    del table["cellGrid"]
    table["content"] = content
    with pytest.raises(DocprocError) as info:
        read_docproc(data)
    assert info.value.reason == "invalid_docproc"
    assert "page 1 block p1-b3: the table's" in str(info.value)


# ── the builder ────────────────────────────────────────────────────────────────────────────────


def test_the_record_is_built_from_the_atrs_docproc_and_the_seed(tmp_path):
    run = ParadataLogger(program="ocr-postprocess", config={}, paradata_dir=None)
    docproc = _bytes(_docproc("scan.atr"))
    built = build_record.build(docproc, str(tmp_path), seed=copy.deepcopy(SEED), logger=run)
    record = json.loads(built.data)
    validate_document(record)

    assert record["doc_id"] == SEED["doc_id"]
    assert record["source"] == {**SEED["source"], "origin": "atr", "page_count": 3, "language": ["cs"]}
    assert [(p["page_index"], p["page"], p["content_status"]) for p in record["pages"]] == [
        (1, "1", "text"),
        (2, "2", "text"),
        (3, "3", "empty"),
    ], "a row for every page of the original, the empty one included (D29)"
    assert record["pages"][0]["canvas"] == {"width": 595.0, "height": 842.0, "unit": "pt"}
    assert "canvas" not in record["pages"][2]
    assert [(row["page"], row["line"], row["block"]) for row in record["lines"]] == [
        ("1", 1, "p1-b0"),
        ("1", 2, "p1-b1"),
        ("1", 3, "p1-b1"),
        ("1", 4, "p1-b3"),
        ("1", 5, "p1-b3"),
        ("2", 1, "p2-b0"),
    ], "from 1 per page, in reading order"
    assert {(row["text_source"], row["bbox_precision"]) for row in record["lines"]} == {("atr", "derived")}
    assert record["content"]["text"] == (
        "Zpráva o archeologickém výzkumu\n\n"
        "Sonda S1 byla vyhloubena u severní hradby.\nV hloubce 40 cm se objevila kulturní vrstva.\n\n"
        "Sonda\tNálezy\nS1\tkeramika\n\n"
        "Nálezy jsou uloženy v depozitáři."
    ), "a block's lines on consecutive lines, a blank line between blocks and between pages (#14)"
    assert not any("categ" in row for row in record["lines"]), "not scored without a classifier"
    assert "assembled" not in record and "provenance" not in record

    run.finalize()
    assert [(i["name"], len(i["sha512"])) for i in run.record["inputs"]] == [
        ("atr/docproc-json", 128),
        ("atrium/document-json", 128),
    ]
    (output,) = run.record["outputs"]
    assert output["name"] == "atrium/document-json"
    assert {"source", "pages", "lines", "content"} <= set(output["record_fields"])
    assert run.record["parameters"] == {"docproc_version": "1.0", "scored": False}


def test_content_text_puts_a_blank_line_between_blocks_and_between_pages(tmp_path):
    """#14 task 3: the lines of one block on consecutive lines, a blank line between blocks and between
    pages, so the passages survive for the enrichment steps. A table's rows are its block's lines."""
    record = json.loads(build_record.build(_bytes(_docproc("tables.atr")), str(tmp_path), seed=SEED).data)
    validate_document(record)
    assert record["content"]["text"] == (
        "Přehled nálezů ze sond\n\n"
        "Sondy S1 a S2 byly založeny u jižní brány.\nNálezy shrnuje tabulka 1.\n\n"
        "Sonda\tHloubka\tNálezy\nS1\t40 cm\tkeramika & zvířecí kosti\nS2\t65 cm\tmince (2 ks)\n"
        "Celkem 3 druhy nálezů\n\n"
        "Tabulka 2 shrnuje vrstvy sondy S1.\n\n"
        "Vrstva\tMocnost\nOrnice\t30 cm\nHlína | písek\t55 cm\n\n"
        "Nálezy jsou uloženy v depozitáři."
    )
    assert [(row["page"], row["line"], row["block"]) for row in record["lines"]][7:] == [
        ("2", 1, "p2-b0"),
        ("2", 2, "p2-b1"),
        ("2", 3, "p2-b1"),
        ("2", 4, "p2-b1"),
        ("2", 5, "p2-b2"),
    ], "the lines keep their pages and blocks; only content.text gains the separators"


def test_a_two_column_page_reads_in_reading_order_not_in_list_or_box_order():
    """#14 task 6: the left column, then the right one, as `readingOrder` says, though the right column is
    listed first and both columns start at the same height. A header and a footer keep their place."""
    page = read_docproc(_docproc("columns.atr")).pages[1]
    assert [block.id for block in page.blocks] == ["p1-b0", "p1-b1", "p1-b2", "p1-b3", "p1-b4", "p1-b5"]
    assert [(line.block, line.text) for line in page.lines] == [
        ("p1-b0", "Hradiště u Nové Vsi"),
        ("p1-b1", "Levý sloupec popisuje sondu S1."),
        ("p1-b1", "Sonda S1 byla založena u valu."),
        ("p1-b2", "V sondě S1 nebyly zjištěny objekty."),
        ("p1-b3", "Pravý sloupec začíná popisem sondy S2."),
        ("p1-b3", "Sonda S2 zachytila zahloubený objekt."),
        ("p1-b4", "Výplň objektu obsahovala keramiku."),
        ("p1-b5", "Výzkumná zpráva 1/2026 — strana 1"),
    ]


def test_running_headers_and_footers_are_lines_of_their_own_blocks(tmp_path):
    """#14 task 6: a running header or footer is a line of its page, linked to its own block (D26), so a
    later rule can recognise it. Whether it belongs in `content.text` is a question for the meeting, so
    this test does not read `content.text`."""
    record = json.loads(build_record.build(_bytes(_docproc("columns.atr")), str(tmp_path), seed=SEED).data)
    validate_document(record)
    rows = [(row["page"], row["line"], row["block"], row["text"]) for row in record["lines"]]
    assert rows[0] == ("1", 1, "p1-b0", "Hradiště u Nové Vsi") and rows[7][2] == "p1-b5"
    assert rows[8:] == [
        ("2", 1, "p2-b0", "Hradiště u Nové Vsi"),
        ("2", 2, "p2-b1", "Závěr: obě sondy potvrdily osídlení."),
        ("2", 3, "p2-b2", "Výzkumná zpráva 1/2026 — strana 2"),
    ]


def test_a_record_without_lines_has_no_text(tmp_path):
    data = _docproc("scan.atr")
    for page in data["pages"]:
        page["blocks"] = [block for block in page["blocks"] if block["type"] == "figure"]
    record = json.loads(build_record.build(_bytes(data), str(tmp_path), seed=SEED).data)
    validate_document(record)
    assert record["content"] == {"text": None} and "lines" not in record


def test_every_line_is_scored_and_an_empty_page_gets_no_score(tmp_path):
    built = build_record.build(_bytes(_docproc("scan.atr")), str(tmp_path), seed=SEED, classify=_classify)
    record = json.loads(built.data)
    validate_document(record)
    assert [row["categ"] for row in record["lines"]] == ["Clear", "Clear", "Clear", "Clear", "Clear", "Clear"]
    pages = {p["page_index"]: p for p in record["pages"]}
    assert (pages[1]["quality_band"], pages[1]["quality_score"]) == ("Clear", 0.9)
    assert not {"quality_score", "quality_band"} & set(pages[3]), "rule 7"
    assert record["quality_summary"]["pages"]["empty"] == 1


def test_a_block_without_line_breaks_is_one_marked_unit(tmp_path):
    """D18 rule 5: a block whose text has no line break is scored as one unit, marked `unit: block`,
    and kept out of the page score and of quality_summary's line counts."""
    document = read_docproc(_docproc("scan.atr"))
    assert [line.unit for line in document.pages[1].lines] == ["block", None, None, None, None]
    built = build_record.build(_bytes(_docproc("scan.atr")), str(tmp_path), seed=SEED, classify=_classify)
    record = json.loads(built.data)
    validate_document(record)
    units = {(row["page"], row["line"]): row.get("unit") for row in record["lines"]}
    assert units == {
        ("1", 1): "block",
        ("1", 2): None,
        ("1", 3): None,
        ("1", 4): None,
        ("1", 5): None,
        ("2", 1): "block",
    }
    assert all("categ" in row and "quality_score" in row for row in record["lines"]), "rule 1: scored all the same"
    pages = {p["page_index"]: p for p in record["pages"]}
    assert pages[1]["quality_score"] == 0.9
    assert not {"quality_score", "quality_band"} & set(pages[2]), "a page of block units only has no page score"
    assert record["quality_summary"]["lines"] == {"total": 6, "by_categ": {"Clear": 4}, "block_units": 2}


def _answer(text, category, score=0.6, lang_score=0.95):
    """A classifier answer with the signals the document passes read (as the common model gives)."""
    return {
        "text": text,
        "category": category,
        "quality_score": score,
        "lang": "ces",
        "lang_score": lang_score,
        "original_lang": "cs",
        "perplexity": 40.0,
        "word_weird": 0.0,
    }


def test_the_batchs_document_passes_run_on_the_built_record(tmp_path):
    """D18 rule 4: identical text gets its modal category, as the batch's dedup pass gives it."""
    docproc = _docproc("scan.atr")
    docproc["pages"][1]["blocks"][0]["content"] = "Sonda S1 byla vyhloubena u severní hradby."

    def classify(texts, notes=None):
        return [_answer(t, "Noisy" if i == len(texts) - 1 else "Clear", 0.9) for i, t in enumerate(texts)]

    record = json.loads(build_record.build(_bytes(docproc), str(tmp_path), seed=SEED, classify=classify).data)
    repeated = [row["categ"] for row in record["lines"] if row["text"] == "Sonda S1 byla vyhloubena u severní hradby."]
    assert repeated == ["Clear", "Clear"], "the last line's Noisy follows its twin's Clear"


def test_answers_without_the_models_signals_pass_through_the_passes():
    from record_scoring import document_passes

    answers = [{"category": "Trash", "quality_score": 0.1}, {"category": "Clear", "quality_score": 0.9}]
    assert document_passes(answers, ["1", "1"]) == answers


def test_the_inverted_scan_sweep_runs_on_scored_lines():
    """The batch's page sweep: most lines of a page without diacritics and with a weak language id."""
    from record_scoring import document_passes

    texts = ["ouesuod plo eqt", "ʇxǝʇ uʍop ǝpısdn", "ssnpʇɐ ʎʞıʎ", "ppo ɐpuɐ ʎʇ", "Hradba stála dál."]
    answers = [_answer(t, "Noisy", 0.3, lang_score=0.2) for t in texts[:4]] + [_answer(texts[4], "Clear", 0.9)]
    out = document_passes(answers, ["1"] * 5)
    assert [a["category"] for a in out[:4]] == ["Trash"] * 4
    assert out[4]["category"] == "Clear"


def test_a_born_digital_docproc_gives_text_layer_lines(tmp_path):
    built = build_record.build(_bytes(_docproc("table.digital-convert")), str(tmp_path), doc_id="T-1")
    record = json.loads(built.data)
    validate_document(record)
    assert record["source"] == {"origin": "digital", "page_count": 1}
    assert [row["bbox_precision"] for row in record["lines"]] == ["measured", "derived", "derived", "measured"]
    assert {row["text_source"] for row in record["lines"]} == {"text-layer"}
    assert record["pages"][0]["canvas"]["width"] == 612.0


def test_a_flow_documents_record_has_no_boxes(tmp_path):
    built = build_record.build(_bytes(_docproc("sample-csv.digital-convert")), str(tmp_path), doc_id="C-1")
    record = json.loads(built.data)
    validate_document(record)
    assert record["source"]["origin"] == "digital"
    assert {row["text_source"] for row in record["lines"]} == {"text-layer"}
    assert all("bbox" not in row and row["bbox_precision"] == "absent" for row in record["lines"])
    assert all("canvas" not in page for page in record["pages"])


def test_an_office_documents_record_has_its_rendered_pages(tmp_path):
    record = json.loads(build_record.build(_bytes(_docproc("rich.digital-convert")), str(tmp_path), doc_id="R-1").data)
    validate_document(record)
    assert [page["canvas"]["unit"] for page in record["pages"]] == ["pt", "pt", "pt"]
    assert {row["bbox_precision"] for row in record["lines"]} >= {"measured", "absent"}


def test_a_page_that_needs_the_atr_fails_the_build(tmp_path):
    """digital-convert's docproc of a page the ATR must read has no text for it: sent alone, it cannot
    give a complete record. The ATR's docproc is the stored one, with this one beside it (H6)."""
    with pytest.raises(DocprocError) as info:
        build_record.build(_bytes(_docproc("garbled.digital-convert")), str(tmp_path), seed=SEED)
    assert info.value.reason == "needs_atr"
    assert list(tmp_path.iterdir()) == []


def test_the_record_needs_a_doc_id(tmp_path):
    with pytest.raises(ValueError, match="doc_id"):
        build_record.build(_bytes(_docproc("scan.atr")), str(tmp_path))


def test_a_classifier_that_loses_lines_fails_the_build(tmp_path):
    with pytest.raises(RuntimeError, match="answered 5 lines for 6"):
        build_record.build(
            _bytes(_docproc("scan.atr")), str(tmp_path), seed=SEED, classify=lambda texts: _classify(texts)[:-1]
        )


# ── the command line ───────────────────────────────────────────────────────────────────────────


def test_the_command_writes_the_record_and_its_paradata(tmp_path):
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps(SEED), encoding="utf-8")
    out, para = tmp_path / "records", tmp_path / "para"
    argv = [
        str(FIXTURES / "scan.atr.docproc.json"),
        "--seed",
        str(seed),
        "--out-dir",
        str(out),
        "--paradata-dir",
        str(para),
    ]
    assert build_record.main(argv, classify=_classify) == 0
    record = json.loads((out / f"{SEED['doc_id']}.document.json").read_text(encoding="utf-8"))
    validate_document(record)
    assert record["lines"][0]["categ"] == "Clear"
    (written,) = para.glob("*_ocr-postprocess.json")
    paradata = json.loads(written.read_text(encoding="utf-8"))
    assert paradata["action_status"] == "completed"
    assert [o["name"] for o in paradata["outputs"]] == ["atrium/document-json"]


def test_a_failed_build_writes_no_record_and_says_so_in_its_paradata(tmp_path, capsys):
    out, para = tmp_path / "records", tmp_path / "para"
    argv = [
        str(FIXTURES / "garbled.digital-convert.docproc.json"),
        "--doc-id",
        "G-1",
        "--out-dir",
        str(out),
        "--paradata-dir",
        str(para),
        "--no-score",
    ]
    assert build_record.main(argv) == 1
    assert not out.exists() or list(out.iterdir()) == []
    (written,) = para.glob("*_ocr-postprocess.json")
    paradata = json.loads(written.read_text(encoding="utf-8"))
    assert paradata["action_status"] == "failed" and "needs_atr" in paradata["error"]
    assert "needs_atr" in capsys.readouterr().err


# ── the service ────────────────────────────────────────────────────────────────────────────────


def _post(docproc: dict, seed: dict | None = SEED, **data):
    files = {"docproc": ("doc.docproc.json", _bytes(docproc), "application/json")}
    if seed is not None:
        files["document_json"] = ("seed.document.json", _bytes(seed), "application/json")
    return client.post("/build_record", files=files, data=data)


def test_build_record_returns_the_record_and_its_action():
    response = _post(_docproc("scan.atr"), score="false")
    assert response.status_code == 200, response.text
    body = response.json()
    atrium_openapi.validate_response(_SPEC, "/build_record", "post", 200, body)
    record = body["document_json"]
    validate_document(record)
    assert body["doc_id"] == record["doc_id"] == SEED["doc_id"]
    action = body["paradata"]
    assert atrium_rocrate.action_problems(action) == []
    assert [e["name"] for e in action["object"]] == ["atr/docproc-json", "atrium/document-json"]
    assert [e["name"] for e in action["result"]] == ["atrium/document-json"]


def test_build_record_scores_with_the_common_model():
    with patch("service.text_api.text_manager.classify_line_texts", create=True, side_effect=_classify):
        response = _post(_docproc("table.digital-convert"), seed=None, doc_id="T-1")
    assert response.status_code == 200, response.text
    lines = response.json()["document_json"]["lines"]
    assert [row["categ"] for row in lines] == ["Clear", "Clear", "Clear", "Clear"]


@pytest.mark.parametrize(
    "name, change, cause",
    [
        ("garbled.digital-convert", None, "needs_atr"),
        ("scan.atr", lambda d: d.update(pages=d["pages"][:1]), "unread_pages"),
        ("scan.atr", lambda d: d.update(version="2.0"), "invalid_docproc"),
        ("scan.atr", lambda d: d["pages"][0]["blocks"][1].update(readingOrder=None), "invalid_docproc"),
        ("tables.atr", lambda d: d["pages"][0]["blocks"][2].update(content="<table></table>"), "invalid_docproc"),
    ],
)
def test_a_docproc_the_builder_cannot_complete_is_422(name, change, cause):
    data = _docproc(name)
    if change:
        change(data)
    response = _post(data, score="false")
    assert response.status_code == 422, response.text
    assert response.json()["cause"] == cause


def test_a_content_limit_fails_the_call_as_422_not_500():
    """D13 (atrium-project#84): a limit that trims, skips or stops content (`ContentLimitError`, a
    `RuntimeError`) is the shared 422 `limit_exceeded`; it used to fall into the 500 `build_failed`."""
    from atrium_limits import ContentLimitError

    def refuse(*args, **kwargs):
        raise ContentLimitError("PPL_MAX_TOKENS", "stopped", count=1, detail="a line over the window")

    with patch("service.text_api.build_record", side_effect=refuse):
        response = _post(_docproc("scan.atr"), score="false")
    assert response.status_code == 422, response.text
    assert response.json()["reason"] == "limit_exceeded"


def test_a_seed_that_fails_the_record_schema_is_422_invalid_record():
    """A seed the builder can read but the record schema refuses (here a SHA-512 that is not one) was a
    500 from the final validation (atrium-project#67 R1)."""
    seed = json.loads(json.dumps(SEED))
    seed["source"]["sha512"] = "not-a-digest"
    response = _post(_docproc("scan.atr"), seed=seed, score="false")
    assert response.status_code == 422, response.text
    assert response.json()["reason"] == "invalid_record"


def test_build_record_needs_a_doc_id():
    response = _post(_docproc("scan.atr"), seed=None, score="false")
    assert response.status_code == 422 and "doc_id" in response.json()["detail"]


def test_info_lists_build_record():
    assert "/build_record" in client.get("/info").json()["endpoints"]


# ── one build, two entry points (atrium-project#84) ─────────────────────────────────────────────


@pytest.mark.parametrize(
    ("fixture", "seed", "doc_id"),
    [
        ("scan.atr", SEED, None),
        ("tables.atr", SEED, None),
        ("table.digital-convert", None, "T-1"),
        ("rich.digital-convert", None, "R-1"),
    ],
)
def test_the_command_and_the_service_build_the_same_record(tmp_path, fixture, seed, doc_id):
    """`build_record.py` and `POST /build_record` run the same `build()`: the same record, byte for
    byte, and the same paradata but for the entry point's own `config` key (`command`/`endpoint`)."""
    argv = [str(FIXTURES / f"{fixture}.docproc.json"), "--out-dir", str(tmp_path / "out")]
    argv += ["--paradata-dir", str(tmp_path / "para")]
    if seed is not None:
        (tmp_path / "seed.json").write_text(json.dumps(seed), encoding="utf-8")
        argv += ["--seed", str(tmp_path / "seed.json")]
    else:
        argv += ["--doc-id", doc_id]
    assert build_record.main(argv, classify=_classify) == 0
    (written,) = (tmp_path / "out").glob("*.document.json")
    cli_record = json.loads(written.read_text(encoding="utf-8"))
    (para,) = (tmp_path / "para").glob("*_ocr-postprocess.json")
    cli = json.loads(para.read_text(encoding="utf-8"))

    files = {"docproc": ("doc.docproc.json", (FIXTURES / f"{fixture}.docproc.json").read_bytes(), "application/json")}
    data = {}
    if seed is not None:
        files["document_json"] = ("seed.json", (tmp_path / "seed.json").read_bytes(), "application/json")
    else:
        data["doc_id"] = doc_id
    with patch("service.text_api.text_manager.classify_line_texts", create=True, side_effect=_classify):
        response = client.post("/build_record", files=files, data=data)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["document_json"] == cli_record
    service = body["paradata"]["paradataRecord"]
    named = lambda entries: sorted((e["name"], e.get("sha512"), e.get("stored", True)) for e in entries)  # noqa: E731
    assert named(cli["inputs"]) == named(service["inputs"]), "the same bytes in, by name and SHA-512"
    assert named(cli["outputs"]) == named(service["outputs"]), "the same record out"
    assert cli["parameters"] == service["parameters"]
    assert {k: v for k, v in cli["config"].items() if k != "command"} == {
        k: v for k, v in service["config"].items() if k != "endpoint"
    }
    assert cli["action_status"] == service["action_status"] == "completed"
