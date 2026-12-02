import pytest

from alto_stats_create import main


def test_alto_stats_cli_help(capsys):
    with pytest.raises(SystemExit) as e:  # argparse exits 0 on --help
        main(["--help"])
    assert e.value.code == 0
    assert "input_folder" in capsys.readouterr().out


def test_alto_stats_missing_args(capsys):
    with pytest.raises(SystemExit) as e:  # missing required positional → exit 2
        main([])
    assert e.value.code == 2
    assert "required" in capsys.readouterr().err.lower()


_ALTO_PAGE = (
    '<?xml version="1.0" encoding="UTF-8"?><alto xmlns="http://www.loc.gov/standards/alto/ns-v3#"><Layout>'
    '<Page ID="P1"><PrintSpace><TextBlock><TextLine><String CONTENT="slovo"/></TextLine></TextBlock>'
    "</PrintSpace></Page></Layout></alto>"
)


def test_a_page_that_cannot_be_read_fails_the_stage_and_its_document_gets_no_rows(tmp_path, monkeypatch):
    """D13: page 2 of `bad` cannot be read, so `bad` gets no row at all (page 1 included), `good` is
    written, the paradata say `failed` and the exit status is 1. It used to be a skip with exit 0, and
    `bad` reached the extract stage as a one-page document."""
    import json

    monkeypatch.chdir(tmp_path)
    pages = tmp_path / "PAGE_ALTO"
    for doc, page, content in (("good", 1, _ALTO_PAGE), ("bad", 1, _ALTO_PAGE), ("bad", 2, "<alto><broken")):
        (pages / doc).mkdir(parents=True, exist_ok=True)
        (pages / doc / f"{doc}-{page}.alto.xml").write_text(content, encoding="utf-8")
    out = tmp_path / "stats.csv"

    assert main([str(pages), "-o", str(out)]) == 1

    rows = out.read_text(encoding="utf-8").splitlines()
    assert [row.split(",")[:2] for row in rows[1:]] == [["good", "1"]]
    (paradata,) = (tmp_path / "paradata").glob("*.json")
    record = json.loads(paradata.read_text(encoding="utf-8"))
    assert record["action_status"] == "failed"
    assert [s["file"] for s in record["skipped_files_detail"]] == ["bad-2.alto.xml"]
    assert main([str(pages / "good"), "-o", str(tmp_path / "good.csv")]) == 0
