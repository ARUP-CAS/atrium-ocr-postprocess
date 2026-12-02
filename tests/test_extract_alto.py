"""
Tests for extract_ALTO_2_TXT.py pure-logic helpers (its hyphen join is text_util's since atrium-project#72).
"""

import document_hook
from atrium_document import DocumentRecord, load_document
from text_util import join_hyphenated_lines as _dehyphenate


def test_dehyphenate_standard_hyphen():
    text = "This is a split-\nword test."
    # The hyphen is removed and the fragments are joined without a space
    assert _dehyphenate(text) == "This is a splitword test.\n"


def test_dehyphenate_multiple_lines():
    text = "First line.\nSec-\nond line.\nThird."
    assert _dehyphenate(text) == "First line.\nSecond line.\nThird.\n"


def test_dehyphenate_no_hyphen():
    text = "Line one\nLine two"
    # Preserves normal line breaks
    assert _dehyphenate(text) == "Line one\nLine two\n"


def test_dehyphenate_typographical_hyphen_variants():
    # \xad (soft hyphen), \u2013 (en-dash), \u2014 (em-dash)
    # FIX: Place the hyphens at the end of the line where the function looks for them
    text = "Soft\xad\nhyphen\nEn\u2013\ndash\nEm\u2014\ndash\n"
    assert _dehyphenate(text) == "Softhyphen\nEndash\nEmdash\n"


# \u2500\u2500 Accretion contract (atrium-project#10) \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
#
# Ported from tests/test_extract_json.py, which had the only copy of this test even
# though all four extract_*.py stages run the IDENTICAL production pattern
# (pages_and_content_from_text -> write_document_block with merge_blocks={"pages"} +
# set_blocks={"content"}). This file and test_extract_llm_alto.py had zero
# document_json references, so the alto-tools and GLM paths' accretion was covered by
# nothing at all \u2014 the uneven coverage that let J1/D2 through elsewhere.


def test_accretion_preserves_unrelated_metadata_and_co_owned_fields(tmp_path):
    """The alto-tools extractor may only touch its own `content` block and its own
    fields inside the field-split `pages` block; every other block, and every other
    tool's fields on a shared `pages` row, must come out exactly as they went in."""
    doc_dir = tmp_path / "doc"
    doc_dir.mkdir()

    # A baseline as earlier stages leave it: page-classification's block and fields,
    # nlp-enrich's entities, and the first-writer-wins `source` (whose `origin` is what
    # authorises this repo to write the positional blocks at all \u2014 Issue #18 \u00a71a).
    with DocumentRecord("CTX88", "page-classification", out_dir=str(doc_dir)) as doc:
        doc.set_source(sha512="b" * 128, filename="CTX88.alto.xml")
        doc.merge_block("pages", [{"page_index": 1, "category": "Text", "category_confidence": 0.88}])
        doc.set_block("page_categories", {"1": "Text"})
    with DocumentRecord.open(
        "CTX88", "nlp-enrich", baseline=str(doc_dir / "CTX88.document.json"), out_dir=str(doc_dir)
    ) as doc:
        doc.set_block("entities", [{"surface": "Brno", "type_teitok": "LOC"}])

    baseline_path = doc_dir / "CTX88.document.json"
    baseline_before = load_document(str(baseline_path))

    # Now the alto-tools extraction contributes its share, exactly as main() does.
    txt_dir = tmp_path / "txt"
    (txt_dir / "CTX88").mkdir(parents=True)
    (txt_dir / "CTX88" / "CTX88-1.txt").write_text("Extracted page text", encoding="utf-8")

    pages, content = document_hook.pages_and_content_from_text(str(txt_dir), "CTX88", [1])
    document_hook.write_document_block(
        str(doc_dir),
        "CTX88",
        merge_blocks={"pages": pages},
        set_blocks={"content": content},
    )

    after = load_document(str(baseline_path))

    assert after["source"] == baseline_before["source"]
    assert after["page_categories"] == baseline_before["page_categories"]
    assert after["entities"] == baseline_before["entities"]

    assert len(after["pages"]) == 1
    row = after["pages"][0]
    assert row["category"] == "Text"
    assert row["category_confidence"] == 0.88
    assert (row["page_index"], row["page"], row["content_status"]) == (1, "1", "text")
    assert "ocr" not in row, "the engine is a paradata parameter since record schema 2.0"

    assert after["content"] == {"text": "Extracted page text"}


def test_main_fails_on_a_failed_page_and_writes_no_record_for_its_document(tmp_path, monkeypatch):
    """D13: page 2 of `bad` is not readable ALTO. The stage exits 1 with `action_status: failed`, `bad` gets
    no record and keeps no text of that page from an earlier run, and `good` is written. It used to exit 0,
    and `bad`'s record was written from page 1 only (or from the earlier run's page 2)."""
    import json
    import os

    import extract_ALTO_2_TXT as ext

    page = (
        '<?xml version="1.0" encoding="UTF-8"?><alto xmlns="http://www.loc.gov/standards/alto/ns-v3#"><Layout>'
        '<Page ID="P1"><PrintSpace><TextBlock><TextLine><String CONTENT="slovo"/></TextLine></TextBlock>'
        "</PrintSpace></Page></Layout></alto>"
    )
    monkeypatch.chdir(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    monkeypatch.setenv("DOCUMENT_JSON_DIR", str(docs))
    out_dir = tmp_path / "PAGE_TXT"
    rows = ["file,page,textlines,illustrations,graphics,strings,path"]
    for doc, number, content in (("good", 1, page), ("bad", 1, page), ("bad", 2, "<alto><broken")):
        src = tmp_path / "PAGE_ALTO" / doc / f"{doc}-{number}.alto.xml"
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text(content, encoding="utf-8")
        rows.append(f"{doc},{number},1,0,0,1,{src}")
    stale = out_dir / "bad" / "bad-2.txt"
    stale.parent.mkdir(parents=True)
    stale.write_text("text of an earlier run", encoding="utf-8")
    st = stale.stat()
    os.utime(stale, ns=(st.st_atime_ns, st.st_mtime_ns - 60 * 10**9))  # older than its input
    csv_path = tmp_path / "stats.csv"
    csv_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(ext, "OUTPUT_TEXT_DIR", str(out_dir))
    monkeypatch.setattr(ext, "MAX_WORKERS", 1)
    monkeypatch.setattr(ext, "tqdm", lambda iterable, **_kw: iterable)  # whatever other modules left

    assert ext.main(["--input-csv", str(csv_path)]) == 1

    assert not stale.exists() and (out_dir / "bad" / "bad-1.txt").read_text(encoding="utf-8") == "slovo\n"
    assert sorted(p.name for p in docs.iterdir()) == ["good.document.json"]
    (paradata,) = (tmp_path / "paradata").glob("*.json")
    record = json.loads(paradata.read_text(encoding="utf-8"))
    assert record["action_status"] == "failed"
    assert [s["file"] for s in record["skipped_files_detail"]] == ["bad-2.alto.xml"]
