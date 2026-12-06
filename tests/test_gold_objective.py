"""
tests/test_gold_objective.py
============================
Guards on the gold-scoring path (`--gold-column`) and on the frame alignment the
offline diff report depends on.

Both halves exist for the same reason: this repository's recurring failure mode
is a harness that returns a confident number about something other than what it
claims to measure. A gold column that silently falls back to the pipeline's own
labels, or a diff report that compares row N against row M, are that failure mode
in two new places.
"""

import csv
import sys
from pathlib import Path

import pandas as pd
import pytest

_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_ROOT), str(_ROOT / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from recategorize_from_csv import (  # noqa: E402
    GOLD_COLUMN_DEFAULT,
    _gold_report,
    annotated_mask,
    attach_gold_sidecar,
    document_decade,
    evaluate_dataframe,
    load_csvs,
    rescore_csv,
)

SAMPLE_DIR = _ROOT / "data_samples" / "DOC_LINE_CATEG"

#: A synthetic gold sidecar in the shape the annotation rounds delivered (the gold sets themselves
#: are on the `research` branch since 2.1.0-beta): key columns, the human label, the round, and
#: documents from two decades so the report's strata have something to split.
_SIDECAR_ROWS = [
    ("CTX192400709", "1", "47", "Noisy", "round_a"),
    ("CTX192500125", "3", "13", "Noisy", "round_a"),
    ("CTX192500200", "1", "26", "Trash", "round_a"),
    ("CTX192600101", "2", "5", "Clear", "round_a"),
    ("CTX201000310", "1", "3", "Clear", "round_b"),
    ("CTX201100042", "4", "18", "Short", "round_b"),
    ("CTX201200077", "2", "9", "Trash", "round_b"),
    ("CTX201300015", "1", "1", "Clear", "round_b"),
]


@pytest.fixture
def sidecar(tmp_path):
    """The synthetic sidecar, written as `--gold-sidecar` reads one."""
    path = tmp_path / "sidecar.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["file", "page_num", "line_num", "gold_categ", "gold_source"])
        writer.writerows(_SIDECAR_ROWS)
    return path


@pytest.fixture
def gold_dir(tmp_path):
    """A per-document gold set: the first sample document with a `gold_categ` column that
    disagrees with its stored categories on two rows, as a human round would."""
    source = sorted(SAMPLE_DIR.glob("*.csv"))[0]
    df = pd.read_csv(source, dtype=str, keep_default_na=False)
    df[GOLD_COLUMN_DEFAULT] = df["categ"]
    flip = {"Clear": "Trash", "Trash": "Clear", "Noisy": "Clear", "Short": "Trash", "Non-text": "Clear"}
    for idx in df.index[:2]:
        df.loc[idx, GOLD_COLUMN_DEFAULT] = flip.get(df.loc[idx, "categ"], "Clear")
    out = tmp_path / "gold"
    out.mkdir()
    df.to_csv(out / source.name, index=False)
    return out


# ---------------------------------------------------------------------------
# The gold column changes the objective, and never silently.
# ---------------------------------------------------------------------------


def test_missing_gold_column_raises_instead_of_scoring_perfectly():
    """The whole point of the flag is that it cannot quietly no-op.

    Falling back to the stored categories would score predictions against
    themselves, i.e. a perfect score, which is worse than a crash because nobody
    goes looking for the cause of good news.
    """
    df = load_csvs(SAMPLE_DIR)
    with pytest.raises(KeyError, match="gold_categ"):
        evaluate_dataframe(df, None, gold_category_column="gold_categ")


def test_gold_objective_differs_from_the_self_referential_one(gold_dir):
    """Scoring against gold must not reproduce scoring against `categ`.

    If these agreed, the flag would be decorative. They differ here because the
    synthetic gold set disagrees with the stored categories on two rows.
    """
    df = load_csvs(gold_dir)
    self_ref = evaluate_dataframe(df, None)
    vs_gold = evaluate_dataframe(df, None, gold_category_column=GOLD_COLUMN_DEFAULT)

    assert self_ref["flip_rate"] == pytest.approx(0.0, abs=1e-9), (
        "the re-score is expected to reproduce the stored categories exactly; "
        "if this fails, the parity guarantee is broken and nothing below is meaningful"
    )
    assert vs_gold["flip_rate"] > 0.0, "gold scoring collapsed onto the self-referential answer"
    assert vs_gold["gold_column"] == GOLD_COLUMN_DEFAULT


def test_gold_report_carries_the_incumbent_comparison(gold_dir):
    """`baseline_vs_gold` is the number that decides adoption.

    Beating the pipeline on the pipeline's own labels means nothing; the trial
    has to beat the shipped labels against humans.
    """
    df = load_csvs(gold_dir)
    metrics = evaluate_dataframe(df, None, gold_category_column=GOLD_COLUMN_DEFAULT)
    assert "baseline_vs_gold" in metrics
    assert "gold_delta_macro_f1" in metrics
    # Nothing was tuned, so the trial IS the incumbent and the delta is zero.
    assert metrics["gold_delta_macro_f1"] == pytest.approx(0.0, abs=1e-9)


def test_blank_gold_cells_are_skipped_not_scored(gold_dir):
    """A partially annotated collection must score only its annotated rows."""
    (gold_csv,) = sorted(gold_dir.glob("*.csv"))
    old, new = rescore_csv(gold_csv)
    full = _gold_report(old, new, GOLD_COLUMN_DEFAULT)
    assert full is not None and full["n"] == len(old)

    blanked = old.copy()
    blanked[GOLD_COLUMN_DEFAULT] = ""
    assert _gold_report(blanked, new, GOLD_COLUMN_DEFAULT) == {"n": 0}

    partial = old.copy()
    partial.loc[partial.index[1:], GOLD_COLUMN_DEFAULT] = ""
    assert _gold_report(partial, new, GOLD_COLUMN_DEFAULT)["n"] == 1


# ---------------------------------------------------------------------------
# Frame alignment: the diff report must be about categories, never row order.
# ---------------------------------------------------------------------------


def test_diff_report_is_invariant_to_on_disk_row_order(tmp_path):
    """Reversing a document's stored row order must not invent category changes.

    Before this was fixed, `rescore_csv` sorted only the `old` frame by
    (page_num, line_num) while `new` came back in input order, and `_report`
    compared them positionally. On a 9-line sample document, reversing the rows
    produced "4 line(s) changed category" while the category COUNTS stayed
    identical -- the signature of a misalignment rather than a real flip.

    This matters beyond cosmetics: `total lines changed category: 0` is the
    parity signal the parameter sweep's notes quoted as evidence that the offline
    re-scorer reproduces production.
    """
    src = SAMPLE_DIR / "CTX000000002.csv"
    original = pd.read_csv(src, dtype=str, keep_default_na=False)

    reversed_path = tmp_path / src.name
    original.iloc[::-1].to_csv(reversed_path, index=False)

    old, new = rescore_csv(reversed_path)

    assert list(old.index) == list(new.index), "rescore_csv returned misaligned frames"
    changed = int((old["categ"].to_numpy() != new["categ"].to_numpy()).sum())
    assert changed == 0, (
        f"{changed} phantom category change(s) from row order alone; "
        "the frames are misaligned, not the categories different"
    )


def test_rescore_csv_returns_frames_sharing_an_index(tmp_path):
    """A weaker, structural version of the guard above, on the shipped samples."""
    for path in sorted(SAMPLE_DIR.glob("*.csv")):
        old, new = rescore_csv(path)
        assert list(old.index) == list(new.index), f"{path.name}: index mismatch"


# ---------------------------------------------------------------------------
# Key-indexed gold sidecars (`--gold-sidecar`).
# ---------------------------------------------------------------------------


def test_sidecar_join_survives_a_locator_type_mismatch(sidecar):
    """The one real failure mode: str page_num against int page_num.

    A sidecar is read as text; a delivered batch may carry its locators as
    integers. Without the coercion both sides are well-formed, the join matches
    nothing, and the run reports "no gold" instead of failing -- this
    repository's recurring bug in a new place.
    """
    gold = pd.read_csv(sidecar, dtype=str, keep_default_na=False).head(3)
    batch = pd.DataFrame(
        {
            "file": list(gold["file"]),
            "page_num": [int(x) for x in gold["page_num"]],
            "line_num": [int(x) for x in gold["line_num"]],
            "text": ["x"] * 3,
            "categ": ["Clear"] * 3,
        },
        index=[7, 8, 9],
    )

    out = attach_gold_sidecar(batch, sidecar, verbose=False)

    assert list(out[GOLD_COLUMN_DEFAULT]) == list(gold["gold_categ"])
    assert list(out.index) == [7, 8, 9], "index must survive; _gold_report realigns on it"
    assert len(out) == len(batch), "a left join must not add or drop rows"


def test_sidecar_keeps_unmatched_rows_and_leaves_their_gold_blank(sidecar):
    """Partial matches are correct, not a failure.

    An annotation round's keys need not all be in the batch being scored, so a
    join that dropped unmatched rows would quietly change the population being
    scored. Blank gold cells are already skipped by `_gold_report`.
    """
    gold = pd.read_csv(sidecar, dtype=str, keep_default_na=False).head(2)
    batch = pd.DataFrame(
        {
            "file": list(gold["file"]) + ["NOT_ANNOTATED"],
            "page_num": [int(x) for x in gold["page_num"]] + [1],
            "line_num": [int(x) for x in gold["line_num"]] + [1],
            "text": ["x"] * 3,
            "categ": ["Clear"] * 3,
        }
    )

    out = attach_gold_sidecar(batch, sidecar, verbose=False)

    assert len(out) == 3
    assert str(out[GOLD_COLUMN_DEFAULT].iloc[2]) in ("nan", "", "None")


def test_sidecar_matching_nothing_raises_instead_of_scoring_no_gold(sidecar):
    """The silent version of this mistake is a run that looks like it used gold."""
    batch = pd.DataFrame({"file": ["NO_SUCH_DOC"], "page_num": [1], "line_num": [1], "text": ["x"], "categ": ["Clear"]})

    with pytest.raises(ValueError, match="matched 0 of"):
        attach_gold_sidecar(batch, sidecar, verbose=False)


def test_sidecar_missing_a_key_column_raises(tmp_path):
    """Same rule as `--gold-column`: malformed input is an error, not a fallback."""
    bad = tmp_path / "bad.csv"
    bad.write_text("file,gold_categ\nDOC,Clear\n", encoding="utf-8")
    batch = pd.DataFrame({"file": ["DOC"], "page_num": [1], "line_num": [1], "text": ["x"], "categ": ["Clear"]})

    with pytest.raises(ValueError, match="missing key column"):
        attach_gold_sidecar(batch, bad, verbose=False)


def test_joined_sidecar_scores_through_the_normal_gold_report(sidecar):
    """End to end: sidecar -> join -> `_gold_report`, with no special casing.

    The join's only job is to put the column where the existing gold path already
    looks for it. If this needed a second scoring route, the design would be wrong.
    """
    gold = pd.read_csv(sidecar, dtype=str, keep_default_na=False).head(4)
    batch = pd.DataFrame(
        {
            "file": list(gold["file"]),
            "page_num": [int(x) for x in gold["page_num"]],
            "line_num": [int(x) for x in gold["line_num"]],
            "text": ["x"] * 4,
            "categ": ["Clear"] * 4,
        }
    )

    joined = attach_gold_sidecar(batch, sidecar, verbose=False)
    perfect = joined.copy()
    perfect["categ"] = list(gold["gold_categ"])

    report = _gold_report(joined, perfect, GOLD_COLUMN_DEFAULT)

    assert report["n"] == 4
    assert report["delta_macro_f1"] > 0, "a perfect re-score must beat an all-Clear incumbent"


# ---------------------------------------------------------------------------
# Partial annotation. THE case every gold test missed, and the one that matters
# once gold arrives as a sidecar joined onto a much larger corpus.
# ---------------------------------------------------------------------------


def _partially_annotated_frame():
    """A sample frame with 2 of 15 rows annotated, as a sidecar join leaves it."""
    df = load_csvs(SAMPLE_DIR)
    df[GOLD_COLUMN_DEFAULT] = ""
    df.loc[df.index[0], GOLD_COLUMN_DEFAULT] = "Clear"
    df.loc[df.index[1], GOLD_COLUMN_DEFAULT] = "Trash"
    return df


def test_unannotated_rows_are_not_scored_as_a_sixth_category():
    """The defect this test exists for, stated as an assertion.

    `normalize_category` maps a blank cell to `""`. Unmasked, that becomes a
    class in the confusion matrix with support equal to the unannotated rows, it
    drags every real class's precision down, and `macro_f1` -- the sweep's
    default objective -- turns into a monotone function of the annotation RATE.
    Measured before the fix on exactly this frame: `line_count` 15 against 2
    annotated, `macro_f1` 0.0278, `flip_rate` 0.9333, and a `''` class of
    support 13.

    Every other gold test in this file uses a fully-annotated frame, which is
    why none of them could see it.
    """
    df = _partially_annotated_frame()
    n_annotated = int(annotated_mask(df, GOLD_COLUMN_DEFAULT).sum())
    assert n_annotated == 2, "premise: only two rows carry a label"

    metrics = evaluate_dataframe(df, gold_category_column=GOLD_COLUMN_DEFAULT)

    assert metrics["line_count"] == n_annotated, "line_count must count annotated rows, not frame rows"
    assert "" not in metrics["confusion"], "blank gold leaked in as a category"
    assert "" not in metrics["per_class_f1"]
    assert 0.0 <= metrics["flip_rate"] <= 1.0


def test_the_two_gold_paths_agree_on_what_annotated_means():
    """`evaluate_dataframe` and `_gold_report` used to disagree, and it mattered.

    `_gold_report` masked; `evaluate_dataframe` -- the path every sweep,
    ablation and A/B trial goes through -- did not. Both now route through
    `annotated_mask`, and this pins that they agree on the count.
    """
    df = _partially_annotated_frame()
    rescored = df.copy()
    report = _gold_report(df, rescored, GOLD_COLUMN_DEFAULT)
    metrics = evaluate_dataframe(df, gold_category_column=GOLD_COLUMN_DEFAULT)
    assert report["n"] == metrics["line_count"]


def test_gold_weights_change_the_score_and_are_opt_in():
    """Sampling weights, which the metrics had no notion of at all.

    Absent a `gold_weight` column nothing changes, so every existing caller is
    untouched. Present, it reweights -- which is the point: this gold set is
    stratified and its strata are inverted relative to the population, worth
    about 10 points of headline agreement.
    """
    df = _partially_annotated_frame()
    unweighted = evaluate_dataframe(df, gold_category_column=GOLD_COLUMN_DEFAULT)

    df["gold_weight"] = "1.0"
    df.loc[df.index[0], "gold_weight"] = "9.0"
    weighted = evaluate_dataframe(df, gold_category_column=GOLD_COLUMN_DEFAULT)

    assert weighted["line_count"] == unweighted["line_count"], "weights must not change the row count"
    assert weighted["flip_rate"] != pytest.approx(unweighted["flip_rate"]), "weights were ignored"


def test_a_malformed_gold_weight_raises_rather_than_being_dropped():
    """A silently-dropped weight is a silently-reweighted objective."""
    df = _partially_annotated_frame()
    df["gold_weight"] = "1.0"
    df.loc[df.index[0], "gold_weight"] = "not-a-number"
    with pytest.raises(ValueError, match="non-numeric"):
        evaluate_dataframe(df, gold_category_column=GOLD_COLUMN_DEFAULT)


@pytest.mark.parametrize(
    "file_id, expected",
    [
        ("CTX192400001", "1920s"),
        ("MTX194500001", "1940s"),
        ("CTX201600001", "2010s"),
        ("MtX202100001", "2020s"),
        ("P009_00014", "unknown"),
        ("", "unknown"),
    ],
)
def test_document_decade_parses_the_archive_naming(file_id, expected):
    assert document_decade(file_id) == expected


def test_the_gold_report_always_shows_its_composition(sidecar):
    """A single agreement figure over a stratified sample hides a weighting choice.

    The issue-#30 sample over-represented the 1920s by ~95x and under-represented
    the 2010s by ~10x; unweighted agreement over it was 62.8% against 72.7%
    reweighted by decade. The report must name the strata so the headline cannot
    be read as a population estimate.
    """
    gold = pd.read_csv(sidecar, dtype=str, keep_default_na=False)
    sample = pd.concat(
        [gold[gold.file.str.startswith("CTX192")].head(4), gold[gold.file.str.startswith("CTX201")].head(4)]
    )
    old = sample.copy()
    old["categ"] = "Clear"
    new = old.copy()
    new["categ"] = old[GOLD_COLUMN_DEFAULT]

    report = _gold_report(old, new, GOLD_COLUMN_DEFAULT)

    assert "strata" in report
    assert "gold_source" in report["strata"], "the two annotation rounds are different populations"
    assert "decade" in report["strata"], "decade is the stratification that is inverted vs the corpus"
    assert {"1920s", "2010s"} <= set(report["strata"]["decade"])
    for group in report["strata"]["decade"].values():
        assert group["n"] > 0 and 0.0 <= group["agreement"] <= 1.0


def test_a_sidecar_swept_in_as_input_is_skipped_not_concatenated(tmp_path):
    """The footgun the gold set's notes could only warn about, now guarded in code.

    The parameter sweep's tools (on the `research` branch) all call
    `load_csvs(..., recursive=True)`. Pointing one of them at the gold
    folder swept `sidecars/issue30_gold_2067.csv` in as if its 2,067
    key-only rows were corpus lines: the run reported 2,082 lines instead of 15
    and printed a complete, plausible, entirely meaningless table. Nothing failed,
    which is the same failure shape as scoring against the pipeline's own labels.

    A frame the re-scorer cannot score is not a frame worth concatenating.
    """
    corpus = tmp_path / "corpus"
    (corpus / "sidecars").mkdir(parents=True)
    (corpus / "CTX000000001.csv").write_text(
        "categ,file,page_num,line_num,text,word_count\nClear,CTX000000001,1,1,vrstva 3,2\n",
        encoding="utf-8",
    )
    (corpus / "sidecars" / "gold.csv").write_text(
        "file,page_num,line_num,gold_categ\nCTX000000001,1,1,Clear\nCTX000000001,1,2,Trash\n",
        encoding="utf-8",
    )

    df = load_csvs(corpus, recursive=True)
    assert len(df) == 1, f"the sidecar's rows were loaded as corpus lines: {len(df)} rows"
    assert "gold_categ" not in df.columns, "sidecar columns leaked into the scoreable frame"


def test_a_directory_of_only_sidecars_is_an_error_not_an_empty_success(tmp_path):
    """Refusing loudly beats returning a frame nothing can be concluded from."""
    only_sidecars = tmp_path / "gold"
    only_sidecars.mkdir()
    (only_sidecars / "gold.csv").write_text(
        "file,page_num,line_num,gold_categ\nCTX000000001,1,1,Clear\n", encoding="utf-8"
    )
    with pytest.raises(FileNotFoundError, match="No scoreable CSV files"):
        load_csvs(only_sidecars, recursive=True)


# ---------------------------------------------------------------------------
# A corpus-level guard applied per document
# ---------------------------------------------------------------------------
#
# `recategorize_from_csv.main()` iterates documents and joins the sidecar onto
# ONE DOCUMENT'S frame at a time. The zero-match guard inside
# `attach_gold_sidecar` answers "wrong batch, or the keys do not correspond" --
# a question about the whole corpus. Per document, zero matches is the normal
# case: 2,067 gold rows over 816 of 822 documents is ~2.5 rows each, and several
# documents carry none at all.
#
# On the cluster this took an 822-document run down at file 1, on
# `CTX000000001.csv` -- a synthetic sample document that sorts first and has no
# gold by construction.
#
# The inconsistency was already visible in the code: `_gold_report`'s docstring
# says it returns None on a missing column "so a mixed directory of annotated and
# un-annotated documents still reports on the annotated ones". The downstream
# function anticipated exactly the case the upstream one rejected.


def test_a_document_with_no_gold_rows_is_not_an_error(tmp_path):
    """The regression that reached the cluster.

    A per-document join must tolerate a document the sidecar says nothing about.
    Without `allow_zero_match` this raises, and the whole run dies on whichever
    un-annotated document happens to sort first.
    """
    sidecar = tmp_path / "gold.csv"
    sidecar.write_text(
        "file,page_num,line_num,gold_categ\nCTX000000002,1,1,Clear\n",
        encoding="utf-8",
    )
    # A document the sidecar has no opinion about.
    unannotated = pd.DataFrame(
        {"file": ["CTX000000001"], "page_num": ["1"], "line_num": ["1"], "text": ["vrstva 3"], "categ": ["Clear"]}
    )

    joined = attach_gold_sidecar(unannotated, sidecar, verbose=False, allow_zero_match=True)

    assert len(joined) == 1, "the join must not drop or duplicate rows"
    assert GOLD_COLUMN_DEFAULT in joined.columns
    assert joined[GOLD_COLUMN_DEFAULT].fillna("").astype(str).str.strip().eq("").all(), (
        "an un-annotated document must come back with a blank gold column, not a label"
    )


def test_the_wrong_batch_guard_is_unchanged_by_default(tmp_path):
    """Relaxing the per-document case must not disarm the corpus-level detector.

    `allow_zero_match` is opt-in for exactly one caller. Everywhere else a
    sidecar that matches nothing is still the wrong batch, and still raises.
    """
    sidecar = tmp_path / "gold.csv"
    sidecar.write_text("file,page_num,line_num,gold_categ\nOTHER_BATCH,1,1,Clear\n", encoding="utf-8")
    frame = pd.DataFrame(
        {"file": ["CTX000000001"], "page_num": ["1"], "line_num": ["1"], "text": ["vrstva 3"], "categ": ["Clear"]}
    )

    with pytest.raises(ValueError, match="matched 0 of"):
        attach_gold_sidecar(frame, sidecar, verbose=False)


def test_mixed_corpus_survives_the_document_that_sorts_first(tmp_path):
    """End to end through the CLI, in the shape the cluster corpus actually has.

    The un-annotated document is named so it sorts FIRST, which is what made this
    fail immediately rather than intermittently.
    """
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    header = "categ,quality_score,file,page_num,line_num,text,original_text,original_lang,orig_lang_score,perplex,perplex_raw,word_count\n"
    (corpus / "CTX000000001.csv").write_text(
        header + "Clear,0.9,CTX000000001,1,1,vrstva 3,vrstva 3,ces_Latn,1.0,30.0,30.0,2\n",
        encoding="utf-8",
    )
    (corpus / "CTX000000002.csv").write_text(
        header + "Clear,0.9,CTX000000002,1,1,vrstva 4,vrstva 4,ces_Latn,1.0,30.0,30.0,2\n",
        encoding="utf-8",
    )
    sidecar = tmp_path / "gold.csv"
    sidecar.write_text("file,page_num,line_num,gold_categ\nCTX000000002,1,1,Noisy\n", encoding="utf-8")

    from tools.recategorize_from_csv import main as rc_main

    rc = rc_main(
        [
            str(corpus),
            "--config",
            str(_ROOT / "setup" / "config.txt"),
            "--report-only",
            "--gold-sidecar",
            str(sidecar),
            "--gold-column",
            GOLD_COLUMN_DEFAULT,
        ]
    )
    assert rc == 0, "a corpus containing an un-annotated document must not fail the run"


def test_gold_preflight_splits_absent_documents_from_drifted_locators(tmp_path):
    """ "Unmatched" on its own is not actionable; these two diagnoses are.

    A document that is not in the corpus means the wrong batch. A document that
    IS in the corpus with a `(page_num, line_num)` that is not means the locators
    drifted between annotation and delivery — GOLD.md already records eight
    calibration rows that could never be found, one of them differing only in the
    stored text. The fixes are completely different, and the old output could not
    tell them apart because it never got past the first document.
    """
    from tools.recategorize_from_csv import gold_preflight

    corpus = tmp_path / "corpus"
    corpus.mkdir()
    header = "categ,file,page_num,line_num,text\n"
    (corpus / "CTX000000002.csv").write_text(
        header + "Clear,CTX000000002,1,1,vrstva 4\nClear,CTX000000002,1,2,malakofauna\n",
        encoding="utf-8",
    )
    sidecar = tmp_path / "gold.csv"
    sidecar.write_text(
        "file,page_num,line_num,gold_categ,gold_source\n"
        "CTX000000002,1,2,Clear,issue30_508\n"  # matches
        "CTX000000002,9,9,Trash,issue30_508\n"  # document here, locator is not
        "CTX999999999,1,1,Noisy,calibration_1567\n",  # document not here at all
        encoding="utf-8",
    )

    report = gold_preflight(corpus, sidecar)

    assert report["matched"] == 1
    assert [tuple(k) for k in report["locator_absent"]] == [("CTX000000002", 9, 9)]
    assert [tuple(k) for k in report["file_absent"]] == [("CTX999999999", 1, 1)]
    assert report["by_source"]["issue30_508"] == {"total": 2, "matched": 1, "unmatched": 1}
    assert report["by_source"]["calibration_1567"]["matched"] == 0


def test_gold_preflight_coerces_locators_like_the_real_join(tmp_path):
    """A sidecar storing "1" against a batch storing 1 must not read as a mismatch.

    The real join runs both sides through `_coerce_locators`; a pre-flight that
    did not would report a clean, confident, entirely false zero — the exact
    failure it exists to rule out.
    """
    from tools.recategorize_from_csv import gold_preflight

    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "CTX000000002.csv").write_text(
        "categ,file,page_num,line_num,text\nClear,CTX000000002,01,007,vrstva\n", encoding="utf-8"
    )
    sidecar = tmp_path / "gold.csv"
    sidecar.write_text("file,page_num,line_num,gold_categ\nCTX000000002,1,7,Clear\n", encoding="utf-8")

    assert gold_preflight(corpus, sidecar)["matched"] == 1


def test_rescore_csv_names_the_problem_instead_of_raising_from_pandas(tmp_path):
    """`KeyError: 'page_num'` is a true statement that helps nobody."""
    bad = tmp_path / "04_witness_candidates.csv"
    bad.write_text(
        "document,text,word_count,categ_current,clauses,gold_categ\nCTX1.csv,rragment,1,Clear,initial_geminate,\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="page_num"):
        rescore_csv(bad)


# ---------------------------------------------------------------------------
# The correctness mask a paired comparison reads (the comparison tools are on the
# `research` branch since 2.1.0-beta)
# ---------------------------------------------------------------------------


def test_correctness_mask_is_opt_in_and_gold_scoped(tmp_path):
    """It must not appear by default: `save_json` serialises this dict with plain json.dumps.

    A numpy array in the metrics dict would break every sweep that writes
    baseline_metrics.json, which is why the mask is behind a keyword.
    """
    corpus = tmp_path / "c"
    corpus.mkdir()
    (corpus / "CTX000000014.csv").write_text(
        "categ,file,page_num,line_num,text,word_count,gold_categ\n"
        "Clear,CTX000000014,1,1,ordinary text here,3,Clear\n"
        "Clear,CTX000000014,1,2,rragment,1,Trash\n",
        encoding="utf-8",
    )
    df = load_csvs(corpus)

    plain = evaluate_dataframe(df, {}, gold_category_column="gold_categ")
    assert "correct_mask" not in plain
    import json

    json.dumps({k: v for k, v in plain.items() if k != "baseline_vs_gold"}, default=str)  # must not raise

    with_mask = evaluate_dataframe(df, {}, gold_category_column="gold_categ", return_correctness=True)
    assert "correct_mask" in with_mask
    assert len(with_mask["correct_mask"]) == 2, "one entry per ANNOTATED row"
    assert "correct_mask" in with_mask["baseline_vs_gold"], "the incumbent needs a mask to be paired against"
