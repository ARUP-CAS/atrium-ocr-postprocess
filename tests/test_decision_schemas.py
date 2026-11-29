"""tests/test_decision_schemas.py — the decision-model formats of decisions/ (#10; ufal/atrium-project#83).

Parked during the AMČR pilot: tools/decide_lines.py's question sets and answers. Both schemas are
valid Draft 2020-12; every committed question set and every example answers file passes its schema;
the line key resolves through the vendored record schema 2.0 (``atrium_document.schema.json``); and
the examples mean what the sets ask.
"""

import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")

from tools import decide_lines as dl  # noqa: E402

DECISIONS = _ROOT / "decisions"
EXAMPLES = sorted((DECISIONS / "examples").glob("*.answers.json"))


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _validator(schema_name):
    record = _load(_ROOT / "atrium_document.schema.json")
    registry = referencing.Registry().with_resource(record["$id"], referencing.Resource.from_contents(record))
    return jsonschema.Draft202012Validator(_load(DECISIONS / schema_name), registry=registry)


def _errors(validator, document):
    return [f"{list(e.absolute_path)}: {e.message}" for e in validator.iter_errors(document)]


@pytest.mark.parametrize("name", ["question_set.schema.json", "answers.schema.json"])
def test_the_schemas_are_valid_draft_2020_12(name):
    schema = _load(DECISIONS / name)
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema["$id"] == f"https://github.com/ufal/atrium-ocr-postprocess/decisions/{name}"


def test_the_committed_sets_are_the_generators_and_nothing_else():
    assert {p.name for p in DECISIONS.glob("*.v*.json")} == {p.name for p in dl.question_sets()}


@pytest.mark.parametrize("path", sorted(dl.question_sets(), key=str), ids=lambda p: p.name)
def test_every_set_passes_its_schema_and_its_digest_holds(path):
    content = _load(path)
    assert _errors(_validator("question_set.schema.json"), content) == []
    assert path.name == f"{content['name']}.v{content['version']}.json"
    view = content["views"]["line"]
    assert view["digest"] == dl.canonical_sha512({"state": view["state"], "questions": view["questions"]})
    assert "sha256" not in json.dumps(content)


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_every_example_passes_the_answers_schema(path):
    assert _errors(_validator("answers.schema.json"), _load(path)) == []


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_every_example_answers_its_sets_questions(path):
    document = _load(path)
    ref = document["set"]
    questions = _load(DECISIONS / f"{ref['name']}.v{ref['version']}.json")["views"]["line"]["questions"]
    for row in document["lines"]:
        assert set(row["answers"]) == set(questions)
        for qid, answer in row["answers"].items():
            if questions[qid]["type"] == "noul":
                assert set(answer) == {"p_true"}
                continue
            assert abs(sum(answer["probabilities"].values()) - 1) < 1e-3
            if questions[qid]["type"] == "choice":
                assert list(answer["probabilities"]) == list(questions[qid]["criteria"])
            else:
                assert set(answer["probabilities"]) == {str(i) for i in range(len(questions[qid]["criteria"]))}
        if ref["name"] == "line_category":
            assert row["selected_by"]  # the category is asked of the tagged lines only


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda d: d.update(model="clef"), "Additional properties"),
        (lambda d: d["lines"][0].update(status="ok"), "Additional properties"),
        (lambda d: d["lines"][0].update(page=1), "is not of type 'string'"),
        (lambda d: d["lines"][0].update(line=0), "less than the minimum"),
        (lambda d: d["lines"][0].update(selected_by=["S6"]), "is not one of"),
        (lambda d: d["subject"].update(source_sha512="ab" * 64), "is a dependency of"),
        (
            lambda d: d["subject"].update(source_filename="in/CTX000000002.pdf", source_sha512="ab" * 64),
            "does not match",
        ),
    ],
    ids=[
        "run data",
        "a request status",
        "a page as a number",
        "line 0",
        "an unknown tag",
        "a hash without its file's name",
        "a path",
    ],
)
def test_the_answers_schema_refuses_run_data_and_bad_keys(change, message):
    document = _load(DECISIONS / "examples" / "line_category.v1.line.answers.json")
    change(document)
    assert any(message in error for error in _errors(_validator("answers.schema.json"), document))
