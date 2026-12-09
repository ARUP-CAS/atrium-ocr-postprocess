"""The document's job crate through the service (atrium-project#84 Q23).

Every operation that answers with `paradata` (`/process`, `/score_record`, `/build_record`) takes the job crate as
`paradata_job` and returns it with the call's run in ocr-postprocess's block, every other block as sent. The models
are stubs: nothing is loaded.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import atrium_openapi
import atrium_rocrate
from atrium_paradata import ParadataLogger
from service.text_api import app

client = TestClient(app)
_SPEC = atrium_openapi.load(Path(__file__).resolve().parent.parent / "service" / "openapi.json")
_DOCPROC = Path(__file__).resolve().parent / "fixtures" / "docproc" / "scan.atr.docproc.json"
_SEED = {
    "doc_id": "C-202000543A-DT-27",
    "source": {"sha512": "a" * 128, "filename": "C-202000543A-DT-27.pdf", "media_type": "application/pdf"},
}


def _earlier_job(tmp_path, doc_id):
    """A job crate as the step before passes it on: one page-classification run in its own block."""
    src, out = tmp_path / f"{doc_id}.pdf", tmp_path / f"{doc_id}.document.json"
    src.write_bytes(b"%PDF-1.7")
    out.write_text("{}", encoding="utf-8")
    logger = ParadataLogger("atrium-page-classification", {"script": "run.py"}, paradata_dir=str(tmp_path / "pc"))
    logger.add_input("original", path=str(src))
    logger.add_output("atrium/document-json", path=str(out))
    record = json.loads(Path(logger.finalize()).read_text(encoding="utf-8"))
    return atrium_rocrate.put_block(atrium_rocrate.job_crate(doc_id), atrium_rocrate.service_of(record), [record])


def _part(job):
    return ("paradata-job.json", atrium_rocrate.to_json(job).encode("utf-8"), "application/json")


def _holds_the_call(before, after, action):
    """`after` is `before` plus the call's action in ocr-postprocess's block, every other block as sent."""
    service = atrium_rocrate.service_of(action)
    assert service == "ocr-postprocess"
    assert atrium_rocrate.check_update(before, after, service) == []
    assert action in atrium_rocrate.job_actions(after)
    assert sorted(atrium_rocrate.blocks_of(after)) == ["atrium-page-classification", "ocr-postprocess"]


def _build(job=None, **data):
    files = {
        "docproc": ("doc.docproc.json", _DOCPROC.read_bytes(), "application/json"),
        "document_json": ("seed.document.json", json.dumps(_SEED).encode("utf-8"), "application/json"),
    }
    if job is not None:
        files["paradata_job"] = _part(job)
    return client.post("/build_record", files=files, data={"score": "false", **data})


def test_build_record_returns_the_job_crate_with_its_run_added(tmp_path):
    job = _earlier_job(tmp_path, _SEED["doc_id"])
    response = _build(job)
    assert response.status_code == 200, response.text
    body = response.json()
    atrium_openapi.validate_response(_SPEC, "/build_record", "post", 200, body)
    _holds_the_call(job, body["paradata_job"], body["paradata"])


def test_without_the_part_the_answer_is_unchanged():
    response = _build()
    assert response.status_code == 200, response.text
    assert "paradata_job" not in response.json()


def test_a_rerun_of_the_build_follows_the_policy(tmp_path, monkeypatch):
    """The same build of the same docproc and seed is one step: `replace` (the default) keeps the later run,
    `fail` refuses it with 409."""
    monkeypatch.delenv("ATRIUM_PARADATA_JOB_ON_RERUN", raising=False)
    first = _build(_earlier_job(tmp_path, _SEED["doc_id"])).json()
    again = _build(first["paradata_job"]).json()
    (run,) = atrium_rocrate.blocks_of(again["paradata_job"])["ocr-postprocess"]
    assert run["run_uuid"] == again["paradata"]["@id"] != first["paradata"]["@id"]

    monkeypatch.setenv("ATRIUM_PARADATA_JOB_ON_RERUN", "fail")
    refused = _build(again["paradata_job"])
    assert (refused.status_code, refused.json()["reason"]) == (409, "invalid_paradata_job")


def test_score_record_returns_the_job_crate_with_its_run_added(tmp_path):
    built = _build().json()["document_json"]
    job = _earlier_job(tmp_path, built["doc_id"])

    def classify(texts, notes=None):
        return [{"line_num": 1, "text": t, "category": "Clear", "quality_score": 0.9, "lang": "ces"} for t in texts]

    with patch("service.text_api.text_manager.classify_line_texts", create=True, side_effect=classify):
        response = client.post(
            "/score_record",
            files={
                "document_json": ("r.document.json", json.dumps(built).encode("utf-8"), "application/json"),
                "paradata_job": _part(job),
            },
        )
    assert response.status_code == 200, response.text
    body = response.json()
    _holds_the_call(job, body["paradata_job"], body["paradata"])


@patch("service.text_api.text_manager.process_text_file", create=True)
def test_process_returns_the_job_crate_with_its_run_added(mock_process, tmp_path):
    mock_process.return_value = {
        "type": "plain_text",
        "cleaned_lines": [{"line_num": 1, "text": "Mocked Line", "category": "Clear"}],
    }
    job = _earlier_job(tmp_path, "document")
    response = client.post(
        "/process",
        files={"file": ("document.txt", b"Mocked Line", "text/plain"), "paradata_job": _part(job)},
        data={"task_type": "text"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    _holds_the_call(job, body["paradata_job"], body["paradata"])


@pytest.mark.parametrize(
    "raw",
    [b"not json", b"[]", b'{"@context": "https://w3id.org/ro/crate/1.2/context", "@graph": []}'],
)
def test_a_part_that_is_not_a_job_crate_is_422_before_any_model_runs(raw):
    with patch("service.text_api.text_manager.classify_line_texts", create=True) as classify:
        files = {
            "docproc": ("doc.docproc.json", _DOCPROC.read_bytes(), "application/json"),
            "document_json": ("seed.document.json", json.dumps(_SEED).encode("utf-8"), "application/json"),
            "paradata_job": ("paradata-job.json", raw, "application/json"),
        }
        response = client.post("/build_record", files=files, data={"score": "true"})
    assert (response.status_code, response.json()["reason"]) == (422, "invalid_paradata_job")
    classify.assert_not_called()


def test_a_service_started_with_the_variable_writes_no_job_crate(tmp_path, monkeypatch):
    """A call writes no paradata file, so it never reads `ATRIUM_PARADATA_JOB`: one set on the service cannot
    gather every request's run into one file."""
    shared = tmp_path / "shared.job.json"
    monkeypatch.setenv("ATRIUM_PARADATA_JOB", str(shared))
    assert _build().status_code == 200
    assert not shared.exists()
