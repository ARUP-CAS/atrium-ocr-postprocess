"""
tests/test_extract_llm_alto.py – Unit tests for the pure image/config helpers in
extract_LLM_ALTO_2_TXT.py.

That module imports torch + transformers at module scope, so those tests only run
where those libraries are fully installed (e.g. the GPU environment). We gate on
the *actual* module import rather than importorskip-ing individual dependency
names, because a partial/namespace install (e.g. a `transformers` on the path
without AutoConfig) would slip past importorskip and then hard-error at
collection. Trying the real import and skipping keeps the rest of the suite
runnable. Only the model-free helpers are covered here — the GLM inference path
needs a live checkpoint.

(atrium-project#10) That skip is now PER-TEST instead of module-level. The accretion
test at the bottom exercises the document-record contribution this stage makes, which
runs entirely through document_hook + atrium_document and needs no ML library at all —
a module-level skip hid it behind dependencies it does not use, and this file's zero
document_json coverage is exactly why the identical pattern went unverified here.

Several other test modules put an empty placeholder module into ``sys.modules`` for torch, tqdm,
fasttext and transformers, so they import without those libraries. Collected before this file,
the placeholders made the import below fail ("cannot import name 'AutoConfig' from
'transformers' (unknown location)") even where the real libraries are installed, and these
tests skipped in every lane. ``_import_past_placeholders`` sets them aside for this one import
and puts them back, so the modules that rely on them are unaffected.
"""

import importlib
import sys

import pytest

import document_hook
from atrium_document import DocumentRecord, load_document

#: The names other test modules stub with an empty ``types.ModuleType``.
_STUBBED = ("torch", "tqdm", "fasttext", "transformers")


def _is_placeholder(module) -> bool:
    # A placeholder is a bare ModuleType: no import spec and no file. A real module has a spec.
    return module is not None and getattr(module, "__spec__", None) is None and not hasattr(module, "__file__")


def _import_past_placeholders(name: str):
    stubs = {n: sys.modules.pop(n) for n in _STUBBED if _is_placeholder(sys.modules.get(n))}
    try:
        return importlib.import_module(name)
    finally:
        sys.modules.update(stubs)


try:
    from PIL import Image

    _extract = _import_past_placeholders("extract_LLM_ALTO_2_TXT")
    _load_extract_config = _extract._load_extract_config
    resize_if_huge = _extract.resize_if_huge
    trim_whitespace = _extract.trim_whitespace

    _GLM_IMPORT_ERROR = None
except Exception as exc:  # torch / transformers / tqdm / pandas / PIL missing or partial
    _GLM_IMPORT_ERROR = exc

needs_glm_deps = pytest.mark.skipif(
    _GLM_IMPORT_ERROR is not None,
    reason=f"extract_LLM_ALTO_2_TXT dependencies unavailable: {_GLM_IMPORT_ERROR}",
)


@needs_glm_deps
def test_resize_if_huge_downscales_longest_side():
    out = resize_if_huge(Image.new("RGB", (4000, 2000), "white"), max_dim=1000)
    assert out.size == (1000, 500)


@needs_glm_deps
def test_resize_if_huge_keeps_small_image():
    out = resize_if_huge(Image.new("RGB", (300, 200), "white"), max_dim=1000)
    assert out.size == (300, 200)


@needs_glm_deps
def test_trim_whitespace_crops_to_content():
    img = Image.new("RGB", (200, 200), "white")
    for x in range(90, 110):
        for y in range(90, 110):
            img.putpixel((x, y), (0, 0, 0))
    out = trim_whitespace(img, padding=5)
    assert out.size[0] < 200 and out.size[1] < 200


@needs_glm_deps
def test_trim_whitespace_blank_image_unchanged():
    out = trim_whitespace(Image.new("RGB", (120, 120), "white"))
    assert out.size == (120, 120)


@needs_glm_deps
def test_load_extract_config_defaults_when_missing(tmp_path):
    cfg = _load_extract_config(str(tmp_path / "nope.txt"))
    assert cfg["model_path"] == "THUDM/glm-4v-9b"
    assert cfg["max_new_tokens"] == 4096


@needs_glm_deps
def test_load_extract_config_reads_overrides(tmp_path):
    cfgfile = tmp_path / "config.txt"
    cfgfile.write_text(
        "[EXTRACT]\nLLM_MODEL = my/model\nLLM_MAX_NEW_TOKENS = 128\nWORKERS_MAX_LLM = 3\n",
        encoding="utf-8",
    )
    cfg = _load_extract_config(str(cfgfile))
    assert cfg["model_path"] == "my/model"
    assert cfg["max_new_tokens"] == 128
    assert cfg["max_workers"] == 3


# ── Accretion contract (atrium-project#10) ────────────────────────────────────
#
# Ported from tests/test_extract_json.py, which held the only copy of this test even
# though all four extract_*.py stages run the IDENTICAL production pattern
# (pages_and_content_from_text -> write_document_block with merge_blocks={"pages"} +
# set_blocks={"content"}). On this path only the engine string differs.


def test_accretion_preserves_unrelated_metadata_and_co_owned_fields(tmp_path):
    """The GLM extractor may only touch its own `content` block and its own fields
    inside the field-split `pages` block; every other block, and every other tool's
    fields on a shared `pages` row, must come out exactly as they went in."""
    doc_dir = tmp_path / "doc"
    doc_dir.mkdir()

    with DocumentRecord("CTX77", "page-classification", out_dir=str(doc_dir)) as doc:
        # `vlm:` is an ORIGIN_ORIGINATORS prefix this repo owns — the truthful origin for
        # a page whose text came out of a vision model rather than an OCR engine, and the
        # value that authorises this stage to write the positional blocks (Issue #18 §1a).
        doc.set_source(sha512="d" * 128, filename="CTX77.alto.xml")
        doc.merge_block("pages", [{"page_index": 1, "category": "Text", "category_confidence": 0.77}])
        doc.set_block("page_categories", {"1": "Text"})
    with DocumentRecord.open(
        "CTX77", "nlp-enrich", baseline=str(doc_dir / "CTX77.document.json"), out_dir=str(doc_dir)
    ) as doc:
        doc.set_block("entities", [{"surface": "Olomouc", "type_teitok": "LOC"}])

    baseline_path = doc_dir / "CTX77.document.json"
    baseline_before = load_document(str(baseline_path))

    txt_dir = tmp_path / "txt"
    (txt_dir / "CTX77").mkdir(parents=True)
    (txt_dir / "CTX77" / "CTX77-1.txt").write_text("Transcribed page text", encoding="utf-8")

    pages, content = document_hook.pages_and_content_from_text(str(txt_dir), "CTX77", [1])
    document_hook.write_document_block(
        str(doc_dir),
        "CTX77",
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
    assert row["category_confidence"] == 0.77
    assert (row["page_index"], row["page"], row["content_status"]) == (1, "1", "text")
    assert "ocr" not in row, "the engine is a paradata parameter since record schema 2.0"

    assert after["content"] == {"text": "Transcribed page text"}


# ── D13: a page that fails fails the stage (atrium-project#84) ─────────────────
#
# main() with the model and the inference replaced needs none of torch, PIL or transformers, so the
# module is imported over stand-ins for them here and the stage logic runs in every lane.


@pytest.fixture
def glm(monkeypatch):
    import types

    torch = types.ModuleType("torch")
    torch.cuda = types.SimpleNamespace(is_available=lambda: False, empty_cache=lambda: None)
    pil = types.ModuleType("PIL")
    for name in ("Image", "ImageFile", "ImageOps"):
        part = types.ModuleType(f"PIL.{name}")
        setattr(pil, name, part)
        monkeypatch.setitem(sys.modules, f"PIL.{name}", part)
    transformers = types.ModuleType("transformers")
    for name in ("AutoConfig", "AutoModelForCausalLM", "AutoTokenizer"):
        setattr(transformers, name, object)
    # A pass-through progress bar: other test modules leave a MagicMock `tqdm`, which iterates nothing.
    tqdm = types.ModuleType("tqdm")
    tqdm.tqdm = lambda iterable, **_kw: iterable
    monkeypatch.setitem(sys.modules, "tqdm", tqdm)
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "PIL", pil)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    monkeypatch.delitem(sys.modules, "extract_LLM_ALTO_2_TXT", raising=False)
    module = importlib.import_module("extract_LLM_ALTO_2_TXT")
    monkeypatch.setattr(module, "load_model", lambda: (None, None))
    yield module
    sys.modules.pop("extract_LLM_ALTO_2_TXT", None)


def test_a_missing_page_statistics_csv_fails_the_glm_stage(glm, tmp_path, monkeypatch):
    """It used to print an error and exit 0, so the pipeline went on to classify stale texts."""
    monkeypatch.chdir(tmp_path)
    assert glm.main(["--input-csv", str(tmp_path / "missing.csv")]) == 1


def test_a_failed_glm_page_fails_the_stage_and_writes_no_record_for_its_document(glm, tmp_path, monkeypatch):
    """D13: `bad` has a page the model gives no text for and a page whose image is missing. The stage exits
    1 with `action_status: failed`, `bad` gets no record and keeps no text of a failed page from an earlier
    run, and `good` is written. It used to exit 0 and write `bad`'s record from the pages that worked."""
    import json
    import os

    monkeypatch.chdir(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    monkeypatch.setenv("DOCUMENT_JSON_DIR", str(docs))
    out_dir = tmp_path / "PAGE_TXT_LLM"
    monkeypatch.setattr(glm, "OUTPUT_TEXT_DIR", str(out_dir))
    images = tmp_path / "img"
    images.mkdir()
    rows = ["file,page,path,image_path"]
    for doc, page in (("good", 1), ("bad", 1), ("bad", 2), ("bad", 3)):
        image = images / f"{doc}-{page}.png"
        if (doc, page) != ("bad", 3):
            image.write_bytes(b"png")
        rows.append(f"{doc},{page},{images / 'x.alto.xml'},{image}")
    csv_path = tmp_path / "stats.csv"
    csv_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    stale = out_dir / "bad" / "bad-2.txt"
    stale.parent.mkdir(parents=True)
    stale.write_text("text of an earlier run", encoding="utf-8")
    st = stale.stat()
    os.utime(stale, ns=(st.st_atime_ns, st.st_mtime_ns - 60 * 10**9))  # older than its image
    monkeypatch.setattr(
        glm, "extract_single_page_glm", lambda _tok, _model, image: None if image.name == "bad-2.png" else "text"
    )

    assert glm.main(["--input-csv", str(csv_path)]) == 1

    assert not stale.exists() and (out_dir / "bad" / "bad-1.txt").exists()
    assert sorted(p.name for p in docs.iterdir()) == ["good.document.json"]
    (paradata,) = (tmp_path / "paradata").glob("*.json")
    record = json.loads(paradata.read_text(encoding="utf-8"))
    assert record["action_status"] == "failed"
    assert sorted(s["file"] for s in record["skipped_files_detail"]) == ["bad-2.png", "bad-3.png"]


def test_a_page_list_without_a_page_fails_the_glm_stage_before_the_model_loads(glm, tmp_path, monkeypatch):
    """D13: a header-only CSV loaded GLM, extracted nothing and exited 0."""
    import json

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PARADATA_DIR", raising=False)
    csv_path = tmp_path / "stats.csv"
    csv_path.write_text("file,page,path,image_path\n", encoding="utf-8")

    def no_model():
        raise AssertionError("the model was loaded for an empty page list")

    monkeypatch.setattr(glm, "load_model", no_model)
    assert glm.main(["--input-csv", str(csv_path)]) == 1
    (paradata,) = (tmp_path / "paradata").glob("*.json")
    record = json.loads(paradata.read_text(encoding="utf-8"))
    assert record["action_status"] == "failed" and record["error"] == "stats.csv lists no page to extract"


def test_a_model_that_does_not_load_fails_the_glm_stage(glm, tmp_path, monkeypatch):
    """The model was loaded before the paradata's `try`: the stage crashed without paradata."""
    import json

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PARADATA_DIR", raising=False)
    csv_path = tmp_path / "stats.csv"
    csv_path.write_text(f"file,page,path,image_path\ndoc,1,{tmp_path / 'x.alto.xml'},{tmp_path / 'x.png'}\n")

    def no_checkpoint():
        raise OSError("no GLM checkpoint")

    monkeypatch.setattr(glm, "load_model", no_checkpoint)
    with pytest.raises(OSError, match="no GLM checkpoint"):
        glm.main(["--input-csv", str(csv_path)])
    (paradata,) = (tmp_path / "paradata").glob("*.json")
    record = json.loads(paradata.read_text(encoding="utf-8"))
    assert record["action_status"] == "failed" and record["error"] == "OSError: no GLM checkpoint"
