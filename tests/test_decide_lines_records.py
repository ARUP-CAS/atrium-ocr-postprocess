"""tests/test_decide_lines_records.py — tools/decide_lines.py on records 2.0 (#10; atrium-project#83).

Parked during the AMČR pilot. A record carries no rule signal, so its lines are scored again: the
model-derived inputs (FastText's label and score, the perplexity) come from a stand-in here, and
everything else is the production scorer, ``classify_TEXT.score_line``, and the record builder's
document passes. No model, GPU or network: ``decision_client.FakeSystemOne`` answers on 127.0.0.1.
"""

import copy
import csv
import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")

import decision_client as dc  # noqa: E402
from tools import decide_lines as dl  # noqa: E402

RECORDS = _ROOT / "data_samples" / "RECORD"
CONFIG = _ROOT / "setup" / "config.txt"


def stub_model_inputs(texts):
    """Czech at 0.99 and a perplexity of 40 for every line: the stand-in for FastText and the LM."""
    return [("ces_Latn", 0.99, 40.0) for _ in texts]


def _lang():
    expected, known = dl._load_lang_config(str(CONFIG))
    return expected, known


def _validator():
    record = json.loads((_ROOT / "atrium_document.schema.json").read_text(encoding="utf-8"))
    registry = referencing.Registry().with_resource(record["$id"], referencing.Resource.from_contents(record))
    schema = json.loads((_ROOT / "decisions" / "answers.schema.json").read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema, registry=registry)


def _answers(out_dir, name):
    path = dl.answers_path(out_dir, name)
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_a_records_lines_become_the_batchs_rows_keyed_by_page_and_line():
    record = dl.read_record(RECORDS / "CTX000000003.document.json")
    rows, lines = dl.record_lines(record, stub_model_inputs, *_lang())
    with_text = [r for r in record["lines"] if r.get("text", "").strip()]
    assert len(rows) == len(lines) == len(with_text)
    assert [(r["page_num"], r["line_num"]) for r in rows] == [(r["page"], r["line"]) for r in with_text]
    assert {(line["row"]["page_num"], line["row"]["line_num"]) for line in lines if line["unit"]} == {
        ("2", 3),
        ("3", 2),
    }
    for line, stored in zip(lines, with_text, strict=True):
        assert line["row"]["categ"] == stored["categ"]  # stored: the record's category
        assert set(dl.PP_COLUMNS) <= set(line["row"])
        if line["rescored"] is not None:
            assert {"word_count", "valid_word_ratio", "categ", "text"} <= set(line["rescored"])
    fast = [line for line in lines if line["rescored"] is None]
    # "1" and the block unit "S1  M 1:50": the pre-filter settles them, before any model
    assert [(line["row"]["page_num"], line["row"]["line_num"]) for line in fast] == [("1", 4), ("3", 2)]
    assert {line["row"]["categ"] for line in fast} == {"Non-text"}
    assert not any(line["drift"] for line in lines)  # the stand-in gives the record's categories back


def test_record_passes_give_the_record_builders_categories_and_say_which_pass_changed_them():
    from record_scoring import document_passes

    entry = {
        "quality_score": 0.9,
        "lang_score": 0.99,
        "original_lang": "ces_Latn",
        "perplexity": 40.0,
        "word_weird": 0.0,
    }
    entries = [
        {**entry, "text": "Sonda S1 byla vyhloubena.", "category": "Clear"},
        {**entry, "text": "Sonda S1 byla vyhloubena.", "category": "Clear"},
        {**entry, "text": "Sonda S1 byla vyhloubena.", "category": "Noisy", "quality_score": 0.7},
        {**entry, "text": "Nálezy jsou uloženy v depozitáři.", "category": "Clear"},
    ]
    pages = ["1", "1", "1", "2"]
    ours = dl.record_passes(copy.deepcopy(entries), pages)
    theirs = document_passes(copy.deepcopy(entries), pages)
    assert [o["categ"] for o in ours] == [t["category"] for t in theirs]
    assert ours[2]["categ"] == "Clear" and ours[2]["pp_dedup"] is True  # identical text: the modal category
    assert not any(o["pp_dedup"] for o in (ours[0], ours[1], ours[3]))


def test_decide_on_records_keys_the_answers_by_the_records_line_key(tmp_path):
    out = tmp_path / "out"
    with dc.FakeSystemOne() as fake:
        code = dl.main(
            ["--records", str(RECORDS), "--out-dir", str(out), "--decide", "--url", fake.url, "--model", "m"],
            model_inputs=stub_model_inputs,
        )
    assert code == 0
    validator = _validator()
    quality = _answers(out, "line_quality")
    assert [d["subject"]["doc_id"] for d in quality] == ["CTX000000001", "CTX000000002", "CTX000000003"]
    for document in quality + _answers(out, "line_category"):
        assert list(validator.iter_errors(document)) == []
        record = json.loads((RECORDS / f"{document['subject']['doc_id']}.document.json").read_text(encoding="utf-8"))
        keys = {(str(r["page"]), r["line"]): r for r in record["lines"]}
        for row in document["lines"]:
            assert (row["page"], row["line"]) in keys
            assert not keys[(row["page"], row["line"])].get("unit")  # a block unit is not asked
    rows = list(csv.DictReader((out / "DOC_LINE_DECIDE.csv").open(encoding="utf-8")))
    assert {r["file"] for r in rows} <= {"CTX000000001", "CTX000000002", "CTX000000003"}
    summary = json.loads((out / "DOC_LINE_DECIDE.summary.json").read_text(encoding="utf-8"))
    assert summary["this_run"]["counts"]["block_units_skipped"] >= 1  # CTX000000003's "Podpis vedoucího výzkumu"
    (record_path,) = (out / "paradata").glob("*.json")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert {"CTX000000003.document.json", "config.txt"} <= {e["name"] for e in record["inputs"]}
    assert "qwen2.5_0.5b" not in {c["name"] for c in record["components"]}  # the perplexity model was stood in
    assert "model_name" not in record["config"]


def test_a_seeded_record_names_its_original_by_file_name_and_sha512(tmp_path):
    record = json.loads((RECORDS / "CTX000000003.document.json").read_text(encoding="utf-8"))
    path = tmp_path / "CTX000000003.document.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    assert dl.document_lines(path, *_lang(), None, stub_model_inputs)[0] == {"doc_id": "CTX000000003"}
    record["source"].update(filename="CTX000000003.pdf", sha512="ab" * 64)  # as the AMČR seed writes them
    path.write_text(json.dumps(record), encoding="utf-8")
    subject = dl.document_lines(path, *_lang(), None, stub_model_inputs)[0]
    assert subject == {"doc_id": "CTX000000003", "source_filename": "CTX000000003.pdf", "source_sha512": "ab" * 64}
    example = json.loads((_ROOT / "decisions" / "examples" / "line_quality.v2.line.answers.json").read_text("utf-8"))
    example["subject"] = subject
    assert list(_validator().iter_errors(example)) == []


def test_selection_on_records_counts_the_block_units_apart(tmp_path):
    out = tmp_path / "out"
    assert (
        dl.main(
            ["--records", str(RECORDS / "CTX000000003.document.json"), "--out-dir", str(out)],
            model_inputs=stub_model_inputs,
        )
        == 0
    )
    counts = json.loads((out / "decide_lines_counts.json").read_text(encoding="utf-8"))
    assert counts["documents"] == 1 and counts["block_units"] == 1 and counts["fast_track"] == 2
    assert counts["failed"] == []


def test_a_1x_record_is_refused_and_listed_and_the_run_exits_1(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    old = json.loads((RECORDS / "CTX000000003.document.json").read_text(encoding="utf-8"))
    old["schema_version"] = "1.3"
    (folder / "OLD.document.json").write_text(json.dumps(old), encoding="utf-8")
    out = tmp_path / "out"
    with dc.FakeSystemOne() as fake:
        code = dl.main(
            ["--records", str(folder), "--out-dir", str(out), "--decide", "--url", fake.url, "--model", "m"],
            model_inputs=stub_model_inputs,
        )
        assert not fake.requests
    assert code == 1
    (record_path,) = (out / "paradata").glob("*.json")
    (skipped,) = json.loads(record_path.read_text(encoding="utf-8"))["skipped_files_detail"]
    assert skipped["file"] == "OLD.document.json" and "not 2.x" in skipped["reason"]


def test_records_refuse_parallel_workers(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        dl.main(["--records", str(RECORDS), "--out-dir", str(tmp_path / "o"), "--workers", "2"])
    assert exc.value.code == 2 and "--workers 1" in capsys.readouterr().err
