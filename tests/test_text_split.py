"""
tests/test_text_split.py — stage 1 of the text-lines method (#31), in-process.

Every test chdirs into tmp_path (ParadataLogger writes ./paradata) and points
text_split.CONFIG_PATH at a scratch config, so nothing touches the repo.
"""

import csv
import json
import os

import pytest

import text_split
from atrium_document import load_document
from tests.text_format_fixtures import (
    compress_bytes,
    docx_bytes,
    eml_bytes,
    make_zip,
    pdf_bytes,
    w_p,
    w_t,
    xlsx_bytes,
)


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DOCUMENT_JSON_DIR", raising=False)
    monkeypatch.delenv("DOCUMENT_SOURCE_ORIGIN", raising=False)
    (tmp_path / "in").mkdir()
    return tmp_path


def _config(tmp_path, monkeypatch, *, json_dir="", origin="", extra="", by_kind=""):
    lines = ["[DOCUMENT]", f"JSON_DIR = {json_dir}", f"SOURCE_ORIGIN = {origin}"]
    if by_kind:
        lines.append(f"SOURCE_ORIGIN_BY_KIND = {by_kind}")
    lines += ["", "[TEXT_INGEST]"]
    lines.append(extra)
    path = tmp_path / "config.txt"
    path.write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.setattr(text_split, "CONFIG_PATH", str(path))
    return path


def _report(out_dir):
    with open(os.path.join(out_dir, "ingest_report.csv"), encoding="utf-8", newline="") as fh:
        return {row["filename"]: row for row in csv.DictReader(fh)}


def _pages_report(out_dir):
    with open(os.path.join(out_dir, "pages_report.csv"), encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _paradata(workdir):
    (path,) = (workdir / "paradata").glob("*.json")
    return json.loads(path.read_text(encoding="utf-8"))


def test_mixed_inputs_one_report_row_each_and_failures_isolated(workdir, monkeypatch):
    """Every file is read on its own: the failed ones get no pages, the others are written, and the
    stage fails (D13: exit 1, `action_status: failed`). It used to exit 0 unless --strict."""
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / "a.txt").write_text("Jedna\nDva\fTři\n", encoding="utf-8")
    (inp / "b.docx").write_bytes(docx_bytes(w_p(w_t("Odstavec"))))
    (inp / "c.pdf").write_bytes(b"%PDF-1.4 truncated")
    (inp / "d.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
    (inp / "e.txt").write_text("\n\n   \n", encoding="utf-8")

    assert text_split.main([str(inp), str(out)]) == 1
    paradata = _paradata(workdir)
    assert paradata["action_status"] == "failed" and "3 of 5 input(s) failed" in paradata["error"]
    assert sorted(s["file"] for s in paradata["skipped_files_detail"]) == ["c.pdf", "d.png", "e.txt"]

    report = _report(out)
    assert {k: (v["status"], v["reason"]) for k, v in report.items()} == {
        "a.txt": ("ok", ""),
        "b.docx": ("ok", ""),
        "c.pdf": ("error", "corrupt"),
        "d.png": ("error", "image_needs_ocr"),
        "e.txt": ("error", "no_text"),
    }
    assert (out / "a" / "a-1.txt").read_text(encoding="utf-8") == "Jedna\nDva\n"
    assert (out / "a" / "a-2.txt").read_text(encoding="utf-8") == "Tři\n"
    assert (out / "b" / "b-1.txt").read_text(encoding="utf-8") == "Odstavec\n"
    assert not (out / "c").exists() and not (out / "e").exists()
    assert report["a.txt"]["pages"] == "2" and report["a.txt"]["lines"] == "3"
    assert report["a.txt"]["origin"] == "ocr:generic" and report["b.docx"]["origin"] == "digital-born-docx"


def test_pdf_pages_report_keeps_empty_pages_and_text_layers(workdir, monkeypatch):
    pytest.importorskip("pypdfium2")
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / "scan.pdf").write_bytes(pdf_bytes([["Text layer."], []], invisible=True))

    assert text_split.main([str(inp), str(out)]) == 0
    assert (out / "scan" / "scan-2.txt").read_text(encoding="utf-8") == ""  # page kept, numbering faithful
    rows = _pages_report(out)
    assert [(r["page"], r["text_layer"], r["needs_ocr_reason"]) for r in rows] == [
        ("1", "ocr", ""),
        ("2", "none", "no extractable text layer"),
    ]
    assert _report(out)["scan.pdf"]["origin"] == "ocr:pdf-text-layer"


def test_ignored_entries_are_reported_not_read(workdir, monkeypatch):
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    for name in (".hidden.txt", "~$lock.docx", ".~lock.x.odt#", "._res.txt", "Thumbs.db"):
        (inp / name).write_bytes(b"x")
    (inp / "sub").mkdir()
    (inp / "real.txt").write_text("text\n", encoding="utf-8")
    if hasattr(os, "symlink"):
        os.symlink(str(inp / "real.txt"), str(inp / "link.txt"))
    if hasattr(os, "mkfifo"):
        os.mkfifo(str(inp / "pipe"))

    assert text_split.main([str(inp), str(out)]) == 0
    report = _report(out)
    assert report["real.txt"]["status"] == "ok"
    ignored = {k for k, v in report.items() if v["status"] == "ignored"}
    assert {".hidden.txt", "~$lock.docx", ".~lock.x.odt#", "._res.txt", "Thumbs.db", "sub"} <= ignored
    if hasattr(os, "mkfifo"):
        assert report["pipe"]["reason"] == "not a regular file"
    if hasattr(os, "symlink"):
        assert report["link.txt"]["reason"] == "symbolic link (not followed)"


def test_doc_id_collisions_first_sorted_file_wins(workdir, monkeypatch):
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / "Report.txt").write_text("upper\n", encoding="utf-8")
    (inp / "report.md").write_text("lower\n", encoding="utf-8")
    # canonical_doc_id -> "report" too. (A dotted "report.v2.pdf" collided only while the hub's
    # KNOWN_PIPELINE_SUFFIXES lacked ".pdf" — atrium-alto-postprocess#31 Phase 5.)
    (inp / "report.pdf").write_bytes(b"%PDF-1.4")

    assert text_split.main([str(inp), str(out)]) == 1, "a file refused as a collision fails the stage (D13)"
    report = _report(out)
    assert report["Report.txt"]["status"] == "ok"
    assert report["report.md"]["reason"] == report["report.pdf"]["reason"] == "doc_id_collision"
    assert (out / "Report" / "Report-1.txt").read_text(encoding="utf-8") == "upper\n"


def test_a_failed_file_fails_the_stage_whatever_the_config_says(workdir, monkeypatch):
    """Strict is the only behaviour (D13): a refused file exits 1 by default, the `[TEXT_INGEST].STRICT`
    key of an older config is not read (whatever its value), and `--strict` / `--no-strict` are gone.
    By default a refused file used to exit 0."""
    inp, out = workdir / "in", workdir / "out"
    (inp / "ok.txt").write_text("x\n", encoding="utf-8")
    (inp / "bad.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8)
    for old_key in ("", "STRICT = false"):
        _config(workdir, monkeypatch, extra=old_key)
        assert text_split.main([str(inp), str(out)]) == 1, old_key
    assert _report(out)["ok.txt"]["status"] == "ok"
    with pytest.raises(SystemExit) as info:
        text_split.main([str(inp), str(out), "--strict"])
    assert info.value.code == 2


def test_rerun_replaces_a_document_by_renaming_it_aside(workdir, monkeypatch):
    """A re-run with a shorter version leaves no stale page 3, no staging and no set-aside dir."""
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / "d.txt").write_text("1\f2\f3\n", encoding="utf-8")
    text_split.main([str(inp), str(out)])
    assert sorted(os.listdir(out / "d")) == ["d-1.txt", "d-2.txt", "d-3.txt"]
    (inp / "d.txt").write_text("1\f2\n", encoding="utf-8")
    text_split.main([str(inp), str(out)])
    assert sorted(os.listdir(out / "d")) == ["d-1.txt", "d-2.txt"]
    assert not [n for n in os.listdir(out) if n.startswith((".tmp-", ".old-"))]


def test_invalid_config_and_missing_input_dir(workdir, monkeypatch):
    _config(workdir, monkeypatch, extra="MAX_PAGES = many")
    assert text_split.main([str(workdir / "in"), str(workdir / "out")]) == 2
    _config(workdir, monkeypatch)
    assert text_split.main([str(workdir / "nope"), str(workdir / "out")]) == 1


def test_bad_cli_arguments_exit_2(workdir):
    with pytest.raises(SystemExit) as info:
        text_split.main(["only-one-arg"])
    assert info.value.code == 2


@pytest.mark.parametrize(
    "doc_id,ok",
    [("CTX1", True), ("", False), ("..", False), ("a\x01b", False), ("x" * 201, False), ("č" * 100, True)],
)
def test_validate_doc_id(doc_id, ok):
    assert (text_split.validate_doc_id(doc_id) is None) is ok


# ── document record: truthful per-class origin ────────────────────────────────


def test_document_record_origin_and_page_count_per_class(workdir, monkeypatch):
    pytest.importorskip("jsonschema")
    docs = workdir / "docs"
    docs.mkdir()
    _config(workdir, monkeypatch, json_dir=str(docs))
    inp, out = workdir / "in", workdir / "out"
    (inp / "t.txt").write_text("text\n", encoding="utf-8")
    (inp / "w.docx").write_bytes(docx_bytes(w_p(w_t("a"), '<w:r><w:br w:type="page"/></w:r>') + w_p(w_t("b"))))
    (inp / "p.xml").write_text(
        '<PcGts xmlns="http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"><Page>'
        '<TextRegion id="r"><TextLine id="l"><TextEquiv><Unicode>ocr</Unicode></TextEquiv></TextLine></TextRegion>'
        "</Page></PcGts>",
        encoding="utf-8",
    )

    assert text_split.main([str(inp), str(out)]) == 0
    t = load_document(str(docs / "t.document.json"))["source"]
    w = load_document(str(docs / "w.document.json"))["source"]
    p = load_document(str(docs / "p.document.json"))["source"]
    # The record holds record schema 2.0's three origins (atrium-project#84); the report keeps
    # the reader's own spelling.
    assert (t["origin"], t["media_type"]) == ("atr", "text/plain")
    assert "page_count" not in t
    # DOCX: born-digital, and no invented page_count (llm-enrich records DOCX as one page).
    assert w["origin"] == "digital" and "page_count" not in w
    assert (p["origin"], p["page_count"]) == ("atr", 1)
    assert [_report(out)[name]["origin"] for name in ("t.txt", "w.docx", "p.xml")] == [
        "ocr:generic",
        "digital-born-docx",
        "ocr:page-xml",
    ]
    # Since record schema 2.0 this repo builds every record (atrium-project#84): a born-digital
    # document is no longer held back to its source (its lines come with the extract stage).
    assert "born-digital" not in _report(out)["w.docx"]["notes"]


def test_source_origin_override_precedence(workdir, monkeypatch):
    docs = workdir / "docs"
    docs.mkdir()
    _config(workdir, monkeypatch, json_dir=str(docs), origin="ocr:from-config")
    inp, out = workdir / "in", workdir / "out"
    (inp / "a.docx").write_bytes(docx_bytes(w_p(w_t("x"))))
    text_split.main([str(inp), str(out), "--source-origin", "ocr:tesseract"])
    assert _report(out)["a.docx"]["origin"] == "ocr:tesseract"
    assert load_document(str(docs / "a.document.json"))["source"]["origin"] == "atr"

    (docs / "a.document.json").unlink()
    text_split.main([str(inp), str(out)])
    assert _report(out)["a.docx"]["origin"] == "ocr:from-config"


def test_paradata_records_the_pdf_component(workdir, monkeypatch):
    pytest.importorskip("pypdfium2")
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / "d.pdf").write_bytes(pdf_bytes([["x y z"]]))
    text_split.main([str(inp), str(out)])
    logs = [json.loads(p.read_text(encoding="utf-8")) for p in (workdir / "paradata").glob("*.json")]
    assert any("pypdfium2" in json.dumps(log) for log in logs)


# ── (#31 Phase 4) output safety, partial reads, strictness, origins ───────────


def test_a_directory_text_split_did_not_write_is_never_replaced(workdir, monkeypatch):
    """Output dir `.` and an input `setup.txt` used to rmtree ./setup."""
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (out / "setup").mkdir(parents=True)
    (out / "setup" / "config.txt").write_text("precious", encoding="utf-8")
    (inp / "setup.txt").write_text("text\n", encoding="utf-8")
    assert text_split.main([str(inp), str(out)]) == 1
    row = _report(out)["setup.txt"]
    assert (row["status"], row["reason"]) == ("error", "output_failed") and "did not write" in row["notes"]
    assert (out / "setup" / "config.txt").read_text(encoding="utf-8") == "precious"
    assert not [n for n in os.listdir(out) if n.startswith((".tmp-", ".old-"))]


def test_a_symlinked_page_dir_is_refused(workdir, monkeypatch):
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    elsewhere = workdir / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "d-1.txt").write_text("keep", encoding="utf-8")
    out.mkdir()
    os.symlink(elsewhere, out / "d")
    (inp / "d.txt").write_text("text\n", encoding="utf-8")
    text_split.main([str(inp), str(out)])
    assert _report(out)["d.txt"]["reason"] == "output_failed"
    assert (elsewhere / "d-1.txt").read_text(encoding="utf-8") == "keep"


def test_a_failed_rerun_removes_the_documents_stale_pages(workdir, monkeypatch):
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / "d.txt").write_text("1\f2\n", encoding="utf-8")
    text_split.main([str(inp), str(out)])
    assert (out / "d" / "d-2.txt").exists()
    (inp / "d.txt").write_bytes(bytes(range(256)) * 8)  # now unreadable
    text_split.main([str(inp), str(out)])
    row = _report(out)["d.txt"]
    assert (row["status"], row["reason"]) == ("error", "binary_content") and "stale_pages_removed" in row["notes"]
    assert not (out / "d").exists()


def test_the_record_is_written_before_the_pages_are_swapped_in(workdir, monkeypatch):
    _config(workdir, monkeypatch, json_dir=str(workdir / "docs"))
    inp, out = workdir / "in", workdir / "out"
    (inp / "d.txt").write_text("text\n", encoding="utf-8")

    def boom(*a, **k):
        raise RuntimeError("record write failed")

    monkeypatch.setattr(text_split.document_hook, "write_document_block", boom)
    assert text_split.main([str(inp), str(out)]) == 1
    row = _report(out)["d.txt"]
    assert (row["status"], row["reason"]) == ("error", "output_failed")
    assert not (out / "d").exists() and not [n for n in os.listdir(out) if n.startswith((".tmp-", ".old-"))]
    assert _pages_report(out) == []


@pytest.mark.parametrize(
    "name, data, note",
    [
        # libxml2's recovery mode reads what it can of broken XML: text may be missing.
        ("r.xml", "<doc><p>dobrý den</p><p>unclosed</doc>", "xml_recovered"),
        # an odd quote count: the CSV is re-read without its quoting, cells may be cut apart.
        ("r.csv", 'page,text\n1,"neuzavřená uvozovka\n2,druhý řádek\n', "csv_unbalanced_quote"),
        # a lone surrogate escape in JSON cannot be written as text: the character is dropped.
        ("r.json", '{"text": "zbytek \\ud800 textu"}', "lone_surrogates_dropped"),
    ],
)
def test_a_read_that_recovered_or_dropped_content_fails_the_document(workdir, monkeypatch, name, data, note):
    """D13, as atrium-digital-convert's `_fail_on_loss` and the service's 422 `content_lost`: recovered
    XML, a CSV re-read without its quoting and dropped characters are content the reading may have lost.
    Each used to be `partial`: written, processed downstream, and exit 0 unless --strict."""
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / name).write_text(data, encoding="utf-8")
    assert text_split.main([str(inp), str(out)]) == 1
    row = _report(out)[name]
    assert (row["status"], row["reason"]) == ("error", "content_lost") and note in row["notes"]
    assert not (out / "r").exists()


def test_replacement_characters_are_partial_and_do_not_fail_the_stage(workdir, monkeypatch):
    """Undecodable bytes become U+FFFD (`decode_replacement`), which classification scores: the file is
    `partial` (written, its reason listed) and does not fail the stage, as digital-convert keeps it."""
    _config(workdir, monkeypatch, extra="FALLBACK_ENCODINGS = cp1250")
    inp, out = workdir / "in", workdir / "out"
    (inp / "r.txt").write_bytes(b"Zpr\x81va o v\xfdzkumu\n")  # 0x81 is no character in cp1250
    assert text_split.main([str(inp), str(out)]) == 0
    row = _report(out)["r.txt"]
    assert (row["status"], row["reason"]) == ("partial", "decode_replacement")
    assert "�" in (out / "r" / "r-1.txt").read_text(encoding="utf-8")
    assert _paradata(workdir)["action_status"] == "completed"


def test_a_read_that_left_content_out_fails_the_document(workdir, monkeypatch):
    """D13 (atrium-project#84), as the service's 422 `content_lost`: a JSONL record that cannot be
    read is content left out, so the document writes no record and no pages, and the stage fails."""
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / "r.jsonl").write_text('{"text": "dobrý"}\n{broken\n{"text": "den"}\n', encoding="utf-8")
    assert text_split.main([str(inp), str(out)]) == 1
    row = _report(out)["r.jsonl"]
    assert (row["status"], row["reason"]) == ("error", "content_lost")
    assert "jsonl_bad_records" in row["notes"]
    assert not (out / "r").exists()
    assert _paradata(workdir)["action_status"] == "failed"


def test_no_strict_is_gone_and_an_old_strict_key_is_not_read(workdir, monkeypatch):
    """`--no-strict` used to override the config and `STRICT` had to be a boolean (exit 2). Now neither
    exists: `--no-strict` is an unknown option, and an old `STRICT` key, whatever it holds, is not read."""
    inp, out = workdir / "in", workdir / "out"
    (inp / "ok.txt").write_text("x\n", encoding="utf-8")
    _config(workdir, monkeypatch, extra="STRICT = ture")
    assert text_split.main([str(inp), str(out)]) == 0
    with pytest.raises(SystemExit) as info:
        text_split.main([str(inp), str(out), "--no-strict"])
    assert info.value.code == 2


def test_the_parts_not_read_by_design_are_recorded_in_the_paradata_limits(workdir, monkeypatch):
    """Page headers and footers and e-mail attachments are not read by design: no loss, but the run says
    so in its paradata `limits` (`sampled`), as /process does. They used to be in the report's notes only."""
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / "w.docx").write_bytes(docx_bytes(w_p(w_t("Tělo")), header="Záhlaví"))
    (inp / "m.eml").write_bytes(eml_bytes("Předmět", plain="Dobrý den.", attachments=2))
    assert text_split.main([str(inp), str(out)]) == 0
    limits = {n["limit"]: n for n in _paradata(workdir)["limits"]}
    assert set(limits) == {"headers_footers_not_read", "email_attachments_skipped"}
    assert (limits["email_attachments_skipped"]["effect"], limits["email_attachments_skipped"]["count"]) == (
        "sampled",
        2,
    )
    assert limits["headers_footers_not_read"]["effect"] == "sampled"


def test_source_origin_by_kind_and_its_precedence(workdir, monkeypatch):
    docs = workdir / "docs"
    docs.mkdir()
    _config(workdir, monkeypatch, json_dir=str(docs), origin="ocr:from-config", by_kind="xlsx = ocr:generic")
    inp, out = workdir / "in", workdir / "out"
    (inp / "s.xlsx").write_bytes(xlsx_bytes([("S", [["buňka"]])]))
    (inp / "w.docx").write_bytes(docx_bytes(w_p(w_t("x"))))

    def origin(name):
        """The origin the run resolved (the report's; the record holds it as `atr`/`digital`)."""
        return {"s": _report(out)["s.xlsx"], "w": _report(out)["w.docx"]}[name]["origin"]

    text_split.main([str(inp), str(out)])
    assert origin("s") == "ocr:generic"  # the per-kind entry beats [DOCUMENT].SOURCE_ORIGIN
    assert origin("w") == "ocr:from-config"
    for f in docs.iterdir():
        f.unlink()
    monkeypatch.setenv("DOCUMENT_SOURCE_ORIGIN", "ocr:from-env")
    text_split.main([str(inp), str(out)])
    assert origin("s") == "ocr:from-env"  # a per-run statement beats every config key
    for f in docs.iterdir():
        f.unlink()
    text_split.main([str(inp), str(out), "--source-origin", "ocr:from-cli"])
    assert origin("s") == "ocr:from-cli"


@pytest.mark.parametrize("value", ["xls = ocr:generic", "xlsx ocr:generic", "xlsx = nonsense", "xlsx=a:b, xlsx=ocr:x"])
def test_a_bad_source_origin_by_kind_exits_2(workdir, monkeypatch, value):
    _config(workdir, monkeypatch, by_kind=value)
    assert text_split.main([str(workdir / "in"), str(workdir / "out")]) == 2


def test_paradata_records_the_reader_options(workdir, monkeypatch):
    _config(workdir, monkeypatch, extra="PAGE_BREAKS = explicit")
    inp, out = workdir / "in", workdir / "out"
    (inp / "a.txt").write_text("x\n", encoding="utf-8")
    text_split.main([str(inp), str(out)])
    logs = [json.loads(p.read_text(encoding="utf-8")) for p in (workdir / "paradata").glob("*text*split*.json")]
    logs = logs or [json.loads(p.read_text(encoding="utf-8")) for p in (workdir / "paradata").glob("*.json")]
    assert any('"page_breaks": "explicit"' in json.dumps(log) for log in logs)


def test_compressed_files_and_zip_bundles_are_one_document_each(workdir, monkeypatch):
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / "g.txt.gz").write_bytes(compress_bytes("Komprimovaný\ntext\n"))
    (inp / "b.zip").write_bytes(make_zip([("p/1.txt", "strana jedna"), ("p/2.txt", "strana dvě")]))
    assert text_split.main([str(inp), str(out)]) == 0
    report = _report(out)
    assert (report["g.txt.gz"]["doc_id"], report["g.txt.gz"]["kind"]) == ("g", "txt")
    assert (report["b.zip"]["kind"], report["b.zip"]["pages"]) == ("zip-bundle", "2")
    assert (out / "b" / "b-2.txt").read_text(encoding="utf-8") == "strana dvě\n"
    assert [r["page_label"] for r in _pages_report(out) if r["file"] == "b"] == ["1", "2"]


def _backdate(path, seconds=3600):
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns - seconds * 10**9, st.st_mtime_ns - seconds * 10**9))
    return os.stat(path).st_mtime_ns


def test_a_rerun_keeps_the_file_times_of_unchanged_pages(workdir, monkeypatch):
    """(#31 Phase 5) Extract and classify resume by file time; a re-run that re-reads an
    unchanged input must not make its pages look new, and a changed page must."""
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / "doc.txt").write_text("strana jedna\fstrana dva\n", encoding="utf-8")
    assert text_split.main([str(inp), str(out)]) == 0
    p1, p2 = out / "doc" / "doc-1.txt", out / "doc" / "doc-2.txt"
    t1, t2 = _backdate(p1), _backdate(p2)

    assert text_split.main([str(inp), str(out)]) == 0
    assert (os.stat(p1).st_mtime_ns, os.stat(p2).st_mtime_ns) == (t1, t2)

    (inp / "doc.txt").write_text("strana jedna\fstrana dva, opravená\n", encoding="utf-8")
    assert text_split.main([str(inp), str(out)]) == 0
    assert os.stat(p1).st_mtime_ns == t1
    assert os.stat(p2).st_mtime_ns > t2
    assert p2.read_text(encoding="utf-8") == "strana dva, opravená\n"


def test_paradata_name_the_files_read_and_written_never_their_paths(workdir, monkeypatch):
    """atrium-project#84 decision 1(c): settings in `config`; the original read, its page files and the
    two reports written are entries by file name and SHA-512; the record by its distribution name."""
    _config(workdir, monkeypatch)
    inp, out = workdir / "in", workdir / "out"
    (inp / "a.txt").write_text("Jedna\nDva\fTři\n", encoding="utf-8")
    assert text_split.main([str(inp), str(out)]) == 0
    data = json.loads(next((workdir / "paradata").glob("*.json")).read_text(encoding="utf-8"))
    assert not {"input_dir", "output_dir"} & set(data["config"])
    assert [e["name"] for e in data["inputs"] if e["name"] != "atrium/document-json"] == ["a.txt"]
    names = [e["name"] for e in data["outputs"] if e["name"] != "atrium/document-json"]
    assert names[-2:] == ["ingest_report.csv", "pages_report.csv"] and len(names) == 4, names
    assert all(len(e["sha512"]) == 128 for e in data["inputs"] + data["outputs"])
    assert str(workdir) not in json.dumps(data)
