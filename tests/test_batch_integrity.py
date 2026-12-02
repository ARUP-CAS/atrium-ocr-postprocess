"""
tests/test_batch_integrity.py
=============================

A batch run that did not finish must not look finished.

Three ways it did, found reading the production path for the 2026-10-16 release:

* **A truncated per-document CSV read as done.** `classify_TEXT` appended rows straight to
  `<doc>.csv` and rewrote it after the document-level passes. A job that died in between (GPU worker lost,
  walltime, an exception) left a partial, never-post-processed file, which the next run's resume check read
  as finished and `aggregate_STAT.py` aggregated into page stats. Rows are now built in `<doc>.csv.part` and
  renamed once whole: a `<doc>.csv` that exists is complete.
* **Exit 0 over missing outputs.** `run_pipeline.py` printed "Pipeline aborted" on stderr and then
  "PIPELINE COMPLETE" and exited 0; `classify_TEXT.main` exited 0 when every document failed or the GPU
  worker was lost. A SLURM job, a Kubernetes Job or CI read success over stale or partial outputs.
* **`page_split.py` exited 0 on a missing input directory** and the pipeline went on with the page
  directories an earlier run left.

No model is loaded: the documents here hold only lines the CPU pre-filter settles (digits are `Non-text`).
"""

import json
import os
import queue
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

import classify_TEXT as LC
import run_pipeline

_ROOT = Path(__file__).resolve().parent.parent


def _task(tmp_path, file_id="doc1", pages=(1,)):
    text_dir = tmp_path / "text"
    (text_dir / file_id).mkdir(parents=True, exist_ok=True)
    out_dir = tmp_path / "output"
    out_dir.mkdir(exist_ok=True)
    group = pd.DataFrame({"file": [file_id] * len(pages), "page": list(pages)})
    return text_dir, out_dir, (file_id, group, str(text_dir), str(out_dir), 128, queue.Queue(), {}, ["ces"], [], None)


def _page(text_dir, text, file_id="doc1", page=1):
    path = text_dir / file_id / f"{file_id}-{page}.txt"
    path.write_text(text, encoding="utf-8")
    return path


def _age(path, seconds):
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns - seconds * 10**9, st.st_mtime_ns - seconds * 10**9))


# ── the per-document CSV ─────────────────────────────────────────────────────────────────────


def test_a_finished_document_leaves_its_csv_and_no_part(tmp_path):
    text_dir, out_dir, task = _task(tmp_path)
    _page(text_dir, "12345 678\n")
    result = LC.process_document(task)
    assert result["status"] == "success", result
    assert (out_dir / "doc1.csv").exists()
    assert not list(out_dir.glob("*.part"))
    assert list(pd.read_csv(out_dir / "doc1.csv", dtype={"file": str})["categ"]) == ["Non-text"]


def test_rows_are_built_under_another_name_than_the_output(tmp_path):
    """While a document is being written its rows are in `<doc>.csv.part`: nothing named `*.csv` exists
    for resume or aggregation to mistake for a finished document."""
    out_dir = tmp_path / "o"
    out_dir.mkdir()
    LC.write_rows_to_doc(out_dir, "docX", [LC._fast_track_row("docX", "1", 1, "12", "12", "", "", "Non-text")])
    assert sorted(p.name for p in out_dir.iterdir()) == ["docX.csv.part"]
    assert not list(out_dir.glob("*.csv"))
    assert LC.doc_part_path(out_dir, "docX") == out_dir / "docX.csv.part"


def test_a_leftover_part_is_never_trusted(tmp_path):
    text_dir, out_dir, task = _task(tmp_path)
    _page(text_dir, "12345 678\n")
    (out_dir / "doc1.csv.part").write_text("file,garbage\nTRUNCATED,row\n", encoding="utf-8")
    result = LC.process_document(task)
    assert result["status"] == "success", result
    assert "TRUNCATED" not in (out_dir / "doc1.csv").read_text(encoding="utf-8")
    assert not list(out_dir.glob("*.part"))


def test_a_document_with_only_a_part_is_classified_not_skipped(tmp_path):
    """The resume check looks for `<doc>.csv`; a run that died left only the `.part`."""
    text_dir, out_dir, task = _task(tmp_path)
    page = _page(text_dir, "12345 678\n")
    _age(page, 60)
    (out_dir / "doc1.csv.part").write_text("half a document", encoding="utf-8")
    assert LC.process_document(task)["status"] == "success"
    assert (out_dir / "doc1.csv").exists()


def test_a_failed_document_leaves_no_output_and_no_part(tmp_path, monkeypatch):
    text_dir, out_dir, task = _task(tmp_path)
    _page(text_dir, "12345 678\n")

    def die(df):
        raise RuntimeError("the document-level pass failed")

    monkeypatch.setattr(LC, "apply_document_postprocessing", die)
    result = LC.process_document(task)
    assert result["status"] == "error" and "document-level pass" in result["reason"]
    assert sorted(out_dir.iterdir()) == [], "nothing a later resume could mistake for a finished document"


def test_a_failed_reclassification_keeps_the_last_complete_output(tmp_path, monkeypatch):
    """The changed page is classified again; if that fails, the previous complete CSV is still there
    (and still older than the page, so the next run tries again)."""
    text_dir, out_dir, task = _task(tmp_path)
    out = out_dir / "doc1.csv"
    out.write_text("previous,complete\n", encoding="utf-8")
    _age(out, 60)
    _page(text_dir, "12345 678\n")
    monkeypatch.setattr(LC, "apply_document_postprocessing", lambda df: (_ for _ in ()).throw(RuntimeError("x")))

    assert LC.process_document(task)["status"] == "error"
    assert out.read_text(encoding="utf-8") == "previous,complete\n"
    assert not list(out_dir.glob("*.part"))
    monkeypatch.undo()
    assert LC.process_document(task)["status"] == "success", "the next run classifies it again"


def test_a_changed_document_left_without_text_loses_its_stale_output(tmp_path):
    """Before, the old CSV was removed up front; it must still not survive a document with no lines."""
    text_dir, out_dir, task = _task(tmp_path)
    out = out_dir / "doc1.csv"
    out.write_text("stale,rows\n", encoding="utf-8")
    _age(out, 60)
    _page(text_dir, "")  # newer than the output, and empty
    result = LC.process_document(task)
    assert result["status"] == "success" and result["lines"] == 0
    assert not out.exists() and not list(out_dir.glob("*.part"))


def test_neither_the_listing_nor_aggregation_sees_a_part(tmp_path):
    (tmp_path / "a.csv").write_text("x", encoding="utf-8")
    (tmp_path / "b.csv.part").write_text("x", encoding="utf-8")
    assert LC.outputs_outside_the_index(tmp_path, ["a"]) == []
    assert [p.name for p in tmp_path.glob("*.csv")] == ["a.csv"]


def test_a_listed_page_without_its_text_fails_the_document(tmp_path):
    """D13: page 2 is in the page index and has no text (its extraction failed). The document used to be
    classified without it, in silence, and read as complete."""
    text_dir, out_dir, task = _task(tmp_path, pages=(1, 2))
    _page(text_dir, "12345 678\n")
    result = LC.process_document(task)
    assert result["status"] == "error" and "page 2 of doc1 has no text file" in result["reason"]
    assert sorted(out_dir.iterdir()) == []


# ── the exit status of classify_TEXT ─────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "total, failed, gpu_lost, fails",
    [
        (10, 0, False, False),  # all classified (or resumed)
        (10, 3, False, True),  # some failed (D13): the stage fails; it used to exit 0 for the rest's sake
        (10, 10, False, True),  # nothing classified
        (1, 1, False, True),
        (10, 0, True, True),  # the GPU worker was lost, whatever else happened
        (0, 0, False, False),  # nothing to do is not a failure
    ],
)
def test_classify_fails_only_when_it_did_not_complete(total, failed, gpu_lost, fails):
    reason = LC.incomplete_reason(total, failed, gpu_lost)
    assert (reason is not None) is fails
    if reason:
        assert f"{failed} of {total}" in reason
        assert ("GPU worker was lost" in reason) is gpu_lost


class _InlineExecutor:
    """A ProcessPoolExecutor that runs each document in this process (no worker, no FastText)."""

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def submit(self, fn, *args):
        from concurrent.futures import Future

        future = Future()
        try:
            future.set_result(fn(*args))
        except Exception as exc:  # pragma: no cover - process_document returns its errors
            future.set_exception(exc)
        return future


def _passthrough(iterable, **_kw):
    return iterable


_passthrough.write = print


class _NoProcess:
    def __init__(self, *args, **kwargs):
        pass

    start = join = terminate = lambda self, *a, **k: None
    is_alive = lambda self: False  # noqa: E731


def test_classify_fails_with_one_failed_document_and_its_paradata_say_so(tmp_path, monkeypatch, capsys):
    """D13: one of two documents fails, so the stage exits non-zero and its paradata say `failed` (fail()
    before finalize()); the other document is classified and kept. It used to warn and exit 0, and even
    a stage that did exit non-zero (every document failed) left paradata saying `completed`."""
    import threading
    import types

    text_dir = tmp_path / "text"
    for doc in ("good", "bad"):
        (text_dir / doc).mkdir(parents=True)
        (text_dir / doc / f"{doc}-1.txt").write_text("12345 678\n", encoding="utf-8")
    index = tmp_path / "stats.csv"
    index.write_text("file,page,path\ngood,1,x\nbad,1,y\n", encoding="utf-8")
    config = tmp_path / "config.txt"
    config.write_text(
        f"[CLASSIFY]\nINPUT_CSV = {index}\nTEXT_DIR = {text_dir}\nOUTPUT_LINES_LOG = {tmp_path / 'categ'}\n"
        "BATCH_SIZE = 8\nWORKERS_MAX = 1\nMODEL_NAME = stand-in\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LANGID_CONFIG", str(config))
    monkeypatch.delenv("LANGID_TEXT_DIR", raising=False)
    monkeypatch.delenv("DOCUMENT_JSON_DIR", raising=False)
    model = types.SimpleNamespace(from_pretrained=lambda *a, **k: None)
    monkeypatch.setitem(
        sys.modules, "transformers", types.SimpleNamespace(AutoTokenizer=model, AutoModelForCausalLM=model)
    )
    monkeypatch.setattr(
        LC.mp, "Manager", lambda: types.SimpleNamespace(Queue=queue.Queue, dict=dict, Event=threading.Event)
    )
    monkeypatch.setattr(LC.mp, "Process", _NoProcess)
    monkeypatch.setattr(LC, "ProcessPoolExecutor", _InlineExecutor)
    monkeypatch.setattr(LC, "tqdm", _passthrough)  # whatever other test modules left in tqdm
    real = LC.apply_document_postprocessing

    def fail_one(df):
        if (df["file"] == "bad").any():
            raise RuntimeError("the document-level pass failed")
        return real(df)

    monkeypatch.setattr(LC, "apply_document_postprocessing", fail_one)

    with pytest.raises(SystemExit) as info:
        LC.main([])
    assert "1 of 2 document(s) failed" in str(info.value.code)
    (paradata,) = (tmp_path / "paradata").glob("*.json")
    record = json.loads(paradata.read_text(encoding="utf-8"))
    assert record["action_status"] == "failed" and "1 of 2 document(s) failed" in record["error"]
    assert [s["file"] for s in record["skipped_files_detail"]] == ["bad"]
    assert (tmp_path / "categ" / "good.csv").exists() and not (tmp_path / "categ" / "bad.csv").exists()


# ── the exit status of run_pipeline ─────────────────────────────────────────────────────────


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    """`run_pipeline.main()` with its stages replaced: stage 1 finishes and leaves paradata, stage 2 is
    given by the test. The three environment variables main() exports are restored afterwards."""
    for name in ("LANGID_CONFIG", "LANGID_TEXT_DIR", "DOCUMENT_JSON_DIR"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setattr(run_pipeline.time, "sleep", lambda s: None)
    summary = tmp_path / "summary.json"
    summary.write_text(
        json.dumps(
            {
                "run_id": "261201-120000",
                "run_uuid": "urn:uuid:0123abcd-0000-4000-8000-000000000000",
                "stage_count": 1,
                "license": "CC BY-NC 4.0",
                "license_url": "https://example.org",
                "intermediate_formats": {"csv": 1},
                "total_duration_seconds": 1,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(run_pipeline, "merge_run_paradata", lambda **kw: str(summary))
    monkeypatch.setattr(sys, "argv", ["run_pipeline.py", "--paradata-dir", str(tmp_path / "para")])

    def install(second_stage):
        calls = []

        def fake_stage(name, cmd, paradata_dir):
            calls.append(name)
            if len(calls) == 1:
                return [str(tmp_path / "stage1.json")]
            return second_stage(name)

        monkeypatch.setattr(run_pipeline, "_run_stage", fake_stage)
        return calls

    return install


def test_a_pipeline_that_finished_exits_zero(pipeline, capsys):
    pipeline(lambda name: [])
    assert run_pipeline.main() == 0
    assert "PIPELINE COMPLETE" in capsys.readouterr().out


def test_a_pipeline_that_aborted_after_a_finished_stage_exits_nonzero(pipeline, capsys):
    def crash(name):
        raise RuntimeError(f"Stage '{name}' failed with exit code 1")

    calls = pipeline(crash)
    assert run_pipeline.main() == 1
    out, err = capsys.readouterr()
    assert len(calls) == 2, "it stopped at the failing stage"
    assert "PIPELINE ABORTED" in out and "PIPELINE COMPLETE" not in out
    assert "failed with exit code 1" in err
    assert "merged 1 logged stage" in out, "the paradata of the stage that finished is still merged"


def test_a_record_asked_for_and_not_written_fails_the_run(pipeline, tmp_path, monkeypatch, capsys):
    """D13: `--document-json-out` names a record no stage wrote. Every stage exited 0, and the run
    used to exit 0 too, with only a line on stderr."""
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(run_pipeline, "_single_input_doc_id", lambda *a: "CTX000000001")
    monkeypatch.setattr(run_pipeline, "_prepare_document_json_bridge", lambda *a: scratch)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_pipeline.py",
            "--paradata-dir",
            str(tmp_path / "para"),
            "--document-json-out",
            str(tmp_path / "out" / "record.json"),
        ],
    )
    pipeline(lambda name: [])
    assert run_pipeline.main() == 1
    assert "was not written" in capsys.readouterr().err
    assert not (tmp_path / "out" / "record.json").exists()


def test_a_record_asked_for_from_a_folder_without_one_input_is_refused(pipeline, tmp_path, monkeypatch, capsys):
    """D13: `--document-json-out` with an input folder that does not hold exactly one file cannot give the
    record. The run used to run every stage, skip the record with a line on stderr and exit 0; now it
    refuses before any stage runs (exit 2)."""
    ran = []
    monkeypatch.setattr(run_pipeline, "_single_input_doc_id", lambda *a: None)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_pipeline.py",
            "--paradata-dir",
            str(tmp_path / "para"),
            "--document-json-out",
            str(tmp_path / "out" / "record.json"),
        ],
    )
    pipeline(lambda name: ran.append(name) or [])
    monkeypatch.setattr(run_pipeline, "_run_stage", lambda name, cmd, paradata_dir: ran.append(name) or [])
    assert run_pipeline.main() == 2
    assert ran == [], "no stage runs when the record asked for cannot be built"
    assert "exactly one input file" in capsys.readouterr().err
    assert not (tmp_path / "out" / "record.json").exists()


def _stage_record(paradata_dir, failed=False):
    """A stage's paradata, as a stage script writes them (`<run_id>-<8 hex>_ocr-postprocess.json`)."""
    from atrium_paradata import ParadataLogger

    run = ParadataLogger("ocr-postprocess", {"script": "stage"}, paradata_dir=str(paradata_dir))
    if failed:
        run.fail("1 of 1 input(s) failed (doc.alto.xml); the stage fails (D13)")
    return run.finalize(input_total=1)


def _summaries(paradata_dir):
    return sorted(paradata_dir.glob("*_pipeline-run.json"))


def test_the_run_summary_is_named_after_its_own_run_id_and_uuid(tmp_path, monkeypatch, capsys):
    """`<run_id>-<8 hex of run_uuid>_ocr-postprocess_pipeline-run.json`, from the summary's own UTC `run_id`
    and `run_uuid`, as the stage files are named. The old `<YYMMDD-HHmmss>_pipeline-run.json` (the local start
    time alone) was one name for two runs started in the same second: the later overwrote the earlier."""
    import re

    para = tmp_path / "para"
    stage = _stage_record(para)
    first = run_pipeline._merge_run_summary([stage], para, None, "layoutreader", [])
    second = run_pipeline._merge_run_summary([stage], para, None, "layoutreader", [])
    assert first != second and _summaries(para) == sorted([Path(first), Path(second)])
    for path in (first, second):
        record = json.loads(Path(path).read_text(encoding="utf-8"))
        assert Path(path).name == run_pipeline.summary_file_name(record)
        uuid8 = record["run_uuid"].rsplit(":", 1)[-1][:8]
        assert Path(path).name == f"{record['run_id']}-{uuid8}_ocr-postprocess_pipeline-run.json"
        assert re.fullmatch(r"\d{6}-\d{6}-[0-9a-f]{8}_ocr-postprocess_pipeline-run\.json", Path(path).name)
    assert not [p for p in para.iterdir() if p.name.startswith(".")], "no temporary file is left behind"
    exact = tmp_path / "out" / "summary.json"
    assert run_pipeline._merge_run_summary([stage], para, str(exact), "layoutreader", []) == str(exact)
    assert len(_summaries(para)) == 2, "--summary-out writes where it is told, nothing in the paradata folder"


def test_an_aborted_run_merges_the_failed_stage_and_its_summary_says_failed(tmp_path, monkeypatch, capsys):
    """D13: the failed stage's paradata (`action_status: failed`) are merged with the finished ones', so the
    run summary says `failed` too. They used to be left out, and the summary of an aborted run said `completed`."""
    para = tmp_path / "para"
    finished, failed = _stage_record(para), _stage_record(para, failed=True)
    for name in ("LANGID_CONFIG", "LANGID_TEXT_DIR", "DOCUMENT_JSON_DIR"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setattr(sys, "argv", ["run_pipeline.py", "--paradata-dir", str(para)])
    calls = []

    def fake_stage(name, cmd, paradata_dir):
        calls.append(name)
        if len(calls) == 1:
            return [finished]
        error = RuntimeError(f"Stage '{name}' failed with exit code 1")
        error.paradata = [failed]
        raise error

    monkeypatch.setattr(run_pipeline, "_run_stage", fake_stage)
    assert run_pipeline.main() == 1
    (summary,) = _summaries(para)
    record = json.loads(summary.read_text(encoding="utf-8"))
    assert record["action_status"] == "failed" and record["stage_count"] == 2
    assert [s["action_status"] for s in record["pipeline_stages"]] == ["completed", "failed"]
    assert "PIPELINE ABORTED" in capsys.readouterr().out


def test_a_failed_stage_hands_its_paradata_to_the_pipeline(tmp_path, monkeypatch):
    """`_run_stage` raises on a non-zero exit with the paradata the stage wrote, for the run summary."""
    monkeypatch.setattr(run_pipeline.time, "sleep", lambda s: None)
    para = tmp_path / "para"
    para.mkdir()
    script = (
        f"import pathlib, sys; pathlib.Path({str(para / 'x_ocr-postprocess.json')!r}).write_text('{{}}'); sys.exit(1)"
    )
    with pytest.raises(RuntimeError, match="exit code 1") as info:
        run_pipeline._run_stage("3. extract", [sys.executable, "-c", script], para)
    assert info.value.paradata == [str(para / "x_ocr-postprocess.json")]


def test_the_record_collector_says_whether_it_wrote(tmp_path):
    from run_pipeline import _collect_document_json_output

    assert _collect_document_json_output(tmp_path, "X-1", str(tmp_path / "out.json")) is False
    (tmp_path / "X-1.document.json").write_text("{}", encoding="utf-8")
    assert _collect_document_json_output(tmp_path, "X-1", str(tmp_path / "out.json")) is True


def test_a_pipeline_whose_first_stage_failed_exits_nonzero(tmp_path, monkeypatch):
    for name in ("LANGID_CONFIG", "LANGID_TEXT_DIR", "DOCUMENT_JSON_DIR"):
        monkeypatch.setenv(name, "x")
    monkeypatch.setattr(sys, "argv", ["run_pipeline.py", "--paradata-dir", str(tmp_path / "para")])

    def crash(name, cmd, paradata_dir):
        raise RuntimeError("Stage failed with exit code 2")

    monkeypatch.setattr(run_pipeline, "_run_stage", crash)
    assert run_pipeline.main() == 1


# ── page_split ───────────────────────────────────────────────────────────────────────────────


def test_page_split_exits_nonzero_on_a_missing_input_directory(tmp_path):
    result = subprocess.run(
        [sys.executable, str(_ROOT / "page_split.py"), str(tmp_path / "nope"), str(tmp_path / "out")],
        capture_output=True,
        text=True,
        cwd=str(_ROOT),
    )
    assert result.returncode == 1
    assert "Input directory not found" in result.stdout
