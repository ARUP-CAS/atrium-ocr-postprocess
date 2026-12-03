"""A stage that stops says so, and an extractor with nothing to extract fails (D13, atrium-project#84).

Three ways a batch run looked finished when it was not, until v2.0.2-beta:

* **A crashed stage recorded `completed`.** The stages finalize their paradata in a ``finally``, which
  wrote ``completed`` over an exception; work done before the logger existed (listing the input folder,
  reading the page list, loading a model) wrote no paradata at all. Now an exception fails the paradata
  and names itself (``document_hook.stage_crashed``).
* **"No pages to extract." exited 0.** An extractor given a page list without a page printed that, wrote
  no paradata and exited 0, so the pipeline went on to classify the texts an earlier run had left.
* **The run summary of an aborted run could say `completed`**, when the stage that stopped had no
  ``failed`` paradata to merge. And the stages wrote their paradata to ``paradata/`` whatever
  ``--paradata-dir`` said, so the pipeline found none of them to merge.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import document_hook
import run_pipeline
from atrium_paradata import ParadataLogger

HEADER = "file,page,textlines,illustrations,graphics,strings,path"
ALTO_PAGE = (
    '<?xml version="1.0" encoding="UTF-8"?><alto xmlns="http://www.loc.gov/standards/alto/ns-v3#"><Layout>'
    '<Page ID="P1"><PrintSpace><TextBlock><TextLine><String CONTENT="slovo"/></TextLine></TextBlock>'
    "</PrintSpace></Page></Layout></alto>"
)


def _only_paradata(folder: Path) -> dict:
    (path,) = folder.glob("*.json")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DOCUMENT_JSON_DIR", raising=False)
    monkeypatch.delenv("PARADATA_DIR", raising=False)
    return tmp_path


def _extractor(name: str, monkeypatch, out_dir: Path):
    import importlib

    module = importlib.import_module(name)
    monkeypatch.setattr(module, "OUTPUT_TEXT_DIR", str(out_dir))
    monkeypatch.setattr(module, "MAX_WORKERS", 1)
    monkeypatch.setattr(module, "tqdm", lambda iterable, **_kw: iterable)  # whatever other modules left
    return module


# ── document_hook ─────────────────────────────────────────────────────────────────────────────────


def test_an_exception_fails_the_paradata_and_a_clean_exit_does_not():
    run = ParadataLogger("ocr-postprocess", {"script": "stage"}, paradata_dir=None)
    document_hook.stage_crashed(run, SystemExit(0))
    document_hook.stage_crashed(run, SystemExit(None))
    assert run.action_status == "completed"
    document_hook.stage_crashed(run, OSError("disk gone"))
    run.finalize()
    assert run.record["action_status"] == "failed" and run.record["error"] == "OSError: disk gone"
    other = ParadataLogger("ocr-postprocess", {"script": "stage"}, paradata_dir=None)
    document_hook.stage_crashed(other, SystemExit(1))
    assert other.action_status == "failed"


def test_the_stage_paradata_folder_follows_the_pipeline(monkeypatch):
    monkeypatch.delenv("PARADATA_DIR", raising=False)
    assert document_hook.stage_paradata_dir() == "paradata"
    monkeypatch.setenv("PARADATA_DIR", "  /runs/para  ")
    assert document_hook.stage_paradata_dir() == "/runs/para"


# ── the extractors: nothing to extract fails ──────────────────────────────────────────────────────


@pytest.mark.parametrize("name", ["extract_ALTO_2_TXT", "extract_JSON_2_TXT"])
def test_a_page_list_without_a_page_fails_the_extractor(name, workdir, monkeypatch, capsys):
    ext = _extractor(name, monkeypatch, workdir / "PAGE_TXT")
    csv_path = workdir / "stats.csv"
    csv_path.write_text(HEADER + "\n", encoding="utf-8")
    para = workdir / "run" / "para"
    monkeypatch.setenv("PARADATA_DIR", str(para))  # as run_pipeline.py passes its --paradata-dir

    assert ext.main(["--input-csv", str(csv_path)]) == 1

    assert "stats.csv lists no page to extract" in capsys.readouterr().err
    record = _only_paradata(para)
    assert record["action_status"] == "failed" and record["error"] == "stats.csv lists no page to extract"
    assert [entry["name"] for entry in record["inputs"]] == ["stats.csv"]
    assert not (workdir / "paradata").exists(), "the stage writes where the pipeline looks"


@pytest.mark.parametrize("name", ["extract_ALTO_2_TXT", "extract_JSON_2_TXT"])
def test_a_missing_page_list_fails_the_extractors_paradata(name, workdir, monkeypatch):
    ext = _extractor(name, monkeypatch, workdir / "PAGE_TXT")
    assert ext.main(["--input-csv", str(workdir / "missing.csv")]) == 1
    record = _only_paradata(workdir / "paradata")
    assert record["action_status"] == "failed" and "missing.csv was not found" in record["error"]


# ── the extractors: a crash fails ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "name, page, content",
    [("extract_ALTO_2_TXT", "doc-1.alto.xml", ALTO_PAGE), ("extract_JSON_2_TXT", "doc-1.json", '{"text": "slovo"}')],
)
def test_a_crashed_extractor_says_failed(name, page, content, workdir, monkeypatch):
    """The record writer raises past the stage: its paradata said `completed` (the `finally`)."""
    ext = _extractor(name, monkeypatch, workdir / "PAGE_TXT")
    src = workdir / "PAGES" / "doc" / page
    src.parent.mkdir(parents=True)
    src.write_text(content, encoding="utf-8")
    csv_path = workdir / "stats.csv"
    csv_path.write_text(f"{HEADER}\ndoc,1,1,0,0,1,{src}\n", encoding="utf-8")

    def record_writer_gone(*_a, **_k):
        raise RuntimeError("record store unreachable")

    monkeypatch.setattr(document_hook, "write_document_block", record_writer_gone)
    with pytest.raises(RuntimeError, match="record store unreachable"):
        ext.main(["--input-csv", str(csv_path)])
    record = _only_paradata(workdir / "paradata")
    assert record["action_status"] == "failed"
    assert record["error"] == "RuntimeError: record store unreachable"


# ── the other stages: a crash before the logger existed ───────────────────────────────────────────


def test_a_stats_stage_that_cannot_list_its_folder_says_failed(workdir):
    """The folder was listed before the logger existed: the stage crashed without paradata."""
    import alto_stats_create

    with pytest.raises(FileNotFoundError):
        alto_stats_create.main([str(workdir / "PAGE_ALTO"), "-o", str(workdir / "stats.csv")])
    record = _only_paradata(workdir / "paradata")
    assert record["action_status"] == "failed" and record["error"].startswith("FileNotFoundError")


def test_classify_says_failed_when_it_stops_before_the_first_document(workdir, monkeypatch):
    """The page index, the model download and the GPU worker came before the logger: a crash in any of
    them left no paradata."""
    import classify_TEXT

    config = workdir / "config.txt"
    config.write_text(
        "[CLASSIFY]\n"
        f"INPUT_CSV = {workdir / 'stats.csv'}\n"
        f"TEXT_DIR = {workdir / 'PAGE_TXT'}\n"
        f"OUTPUT_LINES_LOG = {workdir / 'CATEG'}\n"
        "BATCH_SIZE = 8\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LANGID_CONFIG", str(config))
    monkeypatch.delenv("LANGID_TEXT_DIR", raising=False)

    def unreadable(_path):
        raise OSError("the page index is unreadable")

    monkeypatch.setattr(classify_TEXT, "load_page_index", unreadable)
    with pytest.raises(OSError, match="unreadable"):
        classify_TEXT.main([])
    record = _only_paradata(workdir / "paradata")
    assert record["action_status"] == "failed"
    assert record["error"] == "OSError: the page index is unreadable"


# ── run_pipeline ──────────────────────────────────────────────────────────────────────────────────


def test_a_stage_writes_its_paradata_where_the_pipeline_looks(tmp_path, monkeypatch):
    monkeypatch.setattr(run_pipeline.time, "sleep", lambda s: None)
    para = tmp_path / "para"
    para.mkdir()
    script = "import os, pathlib; pathlib.Path(os.environ['PARADATA_DIR'], 'x_ocr-postprocess.json').write_text('{}')"
    assert run_pipeline._run_stage("2. stats", [sys.executable, "-c", script], para) == [
        str(para / "x_ocr-postprocess.json")
    ]


def _completed_stage(paradata_dir: Path) -> str:
    return ParadataLogger("ocr-postprocess", {"script": "stage"}, paradata_dir=str(paradata_dir)).finalize(
        input_total=1
    )


@pytest.mark.parametrize("left_paradata", [True, False], ids=["completed-paradata", "no-paradata"])
def test_an_aborted_run_says_failed_whatever_the_stage_that_stopped_wrote(left_paradata, tmp_path, monkeypatch):
    """The stage that stopped left `completed` paradata (a crash under the old `finally`) or none at all:
    the summary merged only `completed` stages, and said `completed`."""
    para = tmp_path / "para"
    finished = _completed_stage(para)
    stopped = _completed_stage(para) if left_paradata else None
    for name in ("LANGID_CONFIG", "LANGID_TEXT_DIR", "DOCUMENT_JSON_DIR"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setattr(sys, "argv", ["run_pipeline.py", "--paradata-dir", str(para)])
    calls = []

    def fake_stage(name, cmd, paradata_dir):
        calls.append(name)
        if len(calls) == 1:
            return [finished]
        error = RuntimeError(f"Stage '{name}' failed with exit code 1")
        error.paradata = [stopped] if stopped else []
        raise error

    monkeypatch.setattr(run_pipeline, "_run_stage", fake_stage)
    assert run_pipeline.main() == 1
    (summary,) = para.glob("*_pipeline-run.json")
    record = json.loads(summary.read_text(encoding="utf-8"))
    assert record["action_status"] == "failed"
    assert record["error"] == f"Stage '{calls[1]}' failed with exit code 1"
    assert record["stage_count"] == (2 if left_paradata else 1)
