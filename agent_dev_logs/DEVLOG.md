# 📓 atrium-ocr-postprocess — agent_dev_logs/DEVLOG.md (timeline index)
> _OCR/ALTO post-processing and line categorization; the successor of atrium-alto-postprocess since 2026-10-01 (#56 there; the open issues were transferred and renumbered). Open issues: #4 (fine-tuning the quality model, deferred past the pilot phase) and #10 (decision models on ambiguous lines, opened 2026-11-06; a sub-issue of atrium-project#83; parked during the pilot phase since 2026-11-11) and #14 (the ATR's docproc as the builder's input, opened 2026-11-16; waits for the open ATR's field list). This repository's part of doc-schema-v2 (atrium-project#84, opened 2026-11-12): `plans/doc-schema-v2.plan.md` — the record builder and scorer from 12 November. #9 (the scheduled-smoke failure of 11-04, scipy) closed 2026-11-04; #8 closed 2026-10-26, #2 2026-10-22, #5 2026-10-20, #1 2026-10-16, #3 2026-10-13 and #6 2026-10-07 (the pairs of #1, #2, #6 and #8 removed 2026-11-19; #3's stays, cited by `setup/config.txt` and a test; #5's, cited by `plans/4.plan.md`). **Starting set of the pilot phase: v1.15.3-beta** (`9ab887a`, 2026-11-04; immutable, with `images.json`; atrium-project#77); **v1.15.4-beta** (11-06, the Galaxy entry point) · **v2.0.0-beta** (2026-11-28, `6008e0c`: record 2.0, the docproc builder, atrium-project#84's decisions; immutable, with `images.json`). Then **v2.0.1-beta** (12-02) and **v2.0.2-beta** (12-04). `test` = `master` = `997230f`: the research split (#29), unreleased until 2.1.0-beta; `research` holds the experiments and takes the files `test` updated by name at each tag release. Hub workflows pinned to `0ba471d` (`v1`). Latest entry: 2026-12-09 (atrium-project#84 Q23: the job crate through the three operations; not pushed). The entries of 2026-10-15 to 10-25 sit before the September ones (not reordered). #3's parameter stages after 2026-10-09, up to `v1.11.0-beta`, are recorded in its digest and plan, not here. Entries before 2026-10-01 use atrium-alto-postprocess's issue numbers._
> _Per-issue detail: `digests/{id}.digest.md` · `plans/{id}.plan.md` · `issues/` exports (source of truth). Cross-repo/hub history lives in `ufal/atrium-project/agent_dev_logs/DEVLOG.md` (deduplicated out of this file)._

## 2026-03-13
- **#2 Update text-category definitions & logic** — Opened by K4TEL: add regex for digits-fused-to-letters and
symbols-inside-words; consider ignoring poorly-scored language during category assignment.

## 2026-03-14
- **#2** — Commit `884316e` first attempt; updated result files included.

## 2026-03-19
- **#2** — motyc shared Dana & Tomáš's expert-reviewed CSV plus a ChatGPT analysis: five categories
(Clear/Noisy/Trash/Non-text/Empty), recoverability as the core axis, key features (symbol ratio, valid-word ratio, perplexity),
starter thresholds, a weighted scoring formula, and an optional decision-tree model.

## 2026-03-20
- **#2** — Commit `391d574` refines the algorithm; documentation updated; full ARUP & ARUB categorization launched.

## 2026-03-22
- **#2** — Commit `5b198e2` adds average-quality-score and ww-ratio columns to the summary files.

## 2026-04-01
- **#2** — Main work moved to the `test` branch; fixing `problems_260327.csv`.

## 2026-04-02
- **#2** — Commit `5bb8b2b` (and prior) attempt a fix; calibration flagged as needed.

## 2026-04-17
- **#2** — Posted the result-file column reference.
- **#3 Calibration of categorization logic** — Opened by K4TEL: define safe European languages (else "Noisy" if
the page is mostly clean-language), use the 0–1 quality score as a real per-category decision factor (e.g.
Trash 0.0–0.3 / Noisy 0.3–0.9 / Clear 0.9–1.0); current v0.13.0 logic copied from the README.

## 2026-04-20
- **#3** — DanaKriv: language-ID failures — Czech `sonda 9` detected "tur" → wrongly Noisy; trash `VX5P3SosAX`
detected "vie" → wrongly Clear; suggested treating any language outside eng/deu/fra/pol as suspect.

## 2026-04-21
- **#3** — Commit `28650e2` adds `TRUSTED_FOREIGN_LANGS` remapping of untrusted FastText results to Czech (so clean
short Czech phrases hit the perplexity-forgiveness path → Clear); commit `2969295` updates samples; full ARUP/ARUB collections to be shared.

## 2026-04-28
- **#3** — DanaKriv feedback: drop the "not in EXPECTED_LANGS and confidence < 0.60" penalty (fix lang confidence to
~0.5?); make the quality score the actual category decision; carefully verify columns on `CTX193001369`.

## 2026-04-29
- **#3** — Quality score is now an explicit weighted sum (valid-word 30%, symbol density 20%, weirdness 20%, perplexity
20%, length 10%); strict thresholds <0.40 → Trash, <0.70 → Noisy, else Clear.

## 2026-05-01
- **#3** — Commit `77b5c75` (v0.14.0) result samples; CPU pre-filter assigns Empty / Non-text before any ML (≥4 chars,
≥30% letters, not digit/symbol-dominated).

## 2026-05-02
- **#3** — Configurable perplexity model via `MODEL_NAME` (Qwen/Qwen2.5-0.5B); commit `a29f420` posts both Qwen-
and GPT-based results (v0.15.0).

## 2026-05-03
- **#3** — Clarified that basing the category **solely** on the quality score is impossible; instead the QS ranges
are matched to the manually-assigned Trash/Noisy/Clear categories.

## 2026-05-04
- **#3** — Error analysis: upside-down/mirror-scanned text wrongly Clear/Noisy (should be Trash), clean short
Czech wrongly downgraded to Noisy; commit `0f90477` swaps distilgpt2 → Qwen2.5-0.5B and re-tunes perplexity
thresholds (`PERPLEXITY_THRESHOLD_MAX` 5000→1000, etc.).

## 2026-05-05
- **#3** — v0.15.1 samples; removed `_` from `ALLOWED_INTERNAL` (it was letting garbled tokens like `b/eralowýřt_`
score as valid and reach Clear); kept `/` for `km/h`-style abbreviations.

## 2026-05-07
- **#3** — Commit `646fc5e`: language trust is now encoded **inside** the score — `lang_score` becomes a
weighted component of `quality_score` rather than a standalone external penalty.

## 2026-05-09
- **#3** — Commit `53a6faa`: further `config_langID.txt` + `text_util_langID.py` changes.

## 2026-05-11
- **#3** — v0.15.2 demo samples; collection-level results shared via Filesender.

## 2026-05-14
- **#3** — DanaKriv: regression — missing spaces between words when reading ALTO (e.g. `obilostkslužběskonečnou`),
affecting some categories; but the Clear category improved (less trash leaking in).

## 2026-05-15
- **#3** — Commit `fddbafd` fixes the space-collapsing bug (an aggressive OCR word-split regex in `pre_filter_line`
was merging single-letter Czech prepositions).

## 2026-05-18
- **#3** — Posted the v0.15.3 categorization-logic diagram.

## 2026-05-27
- **#3** — Released v0.15.4 with unit tests on main.

## 2026-05-28
- **#3** — Requested review of shared data + relating computed factors to the QS to define/edit/remove rules.
- **#4 Documentation of categorization logic** — Opened by K4TEL (structured README, edge-case unit tests,
document overrides). Commit `eeb4e7a` extends the README; motyc: don't close issues until follow-ups are solved;
keep #4 open until the README is confirmed fine.

## 2026-06-02
- **#3** — DanaKriv TODO: fix the Lang / Lang_score columns first (`deu` wrongly changed to `ces` on `CTX192900489`;
non-trusted languages should score 0.75) — no further analysis until the data is trustworthy.

## 2026-06-03
- **#3** — `quality_score_exceptions.txt` posted; `CTX192900489` + `CTX192100040` reserved as next-version test
cases; multi-character symbols now ignored; `deu`→`ces` mis-mapping addressed.

## 2026-06-15
- **#3** — Opus Max review: Task 2 (QS drives the category) done & released in v0.15.4 — pure threshold routing
on `quality_score` + 3 structural overrides replaced the old ~150-line penalty cascade.

## 2026-06-16
- **#3** — Sample files updated; v0.18.0 (changes A & B); DanaKriv: the updated samples look weird; K4TEL: a test let
bad output through, fix coming tomorrow.

## 2026-06-17
- **#3** — Corrected `CTX192100040` / `CTX192900489` CSVs for the meeting; the Qwen 2.5 pipeline had to run on the cluster GPU.

## 2026-06-18
- **#3** — DanaKriv posted meeting notes; post-meeting column changes (`categ` + `quality_score` first; add
`original_lang`/`orig_lang_score`); failing-test report + options; updated samples (commits `5672d0e`, `f0a8a3d`).

## 2026-06-19
- **#3** — Commits `4dfc084` / `85fd4b9`: the rotation/inversion trap is fixed (decoupled `rot_ratio` from weirdness);
Gemini 3.1 Pro CSV review; **v0.19.0** major update — rotation moved out of `compute_quality_score()` into a
lexicon-based per-line override + an expanded page-level sweep, two immediate-Trash overrides, one diagnostic column.
- **#4** — README updated to match (cross-linked from #3).

## 2026-06-20
- **#3** — Post-v0.19.0: four new boundary thresholds (`PPL_EXTREME_MIN`, `EXTREME_LANG_CONF`, `LOWPPL_CZECH_CLEAR_MAX`,
`CZECH_CLEAR_GARBAGE_MAX`); a few questionable `CTX192601143` cases remain.

## 2026-06-21
- **#4** — Commit `5868b0f` refines the current-state logic description across all markdown files.

## 2026-06-22
- **#3** — Released **v0.19.2** (technical fixes, logic unchanged); DanaKriv: don't send the whole collection until
samples are approved, and the lang_score 0.5/0.75 variants are missing — "keep agreements!"; K4TEL provided the 0.5
versions; the `tools/recategorize_from_csv.py` helper (with `--help`) runs after config edits.

## 2026-06-24
- **#3** — Cross-referenced #5 for the parameter-set analysis.
- **#5 Small model for config-constant importance** — Opened by K4TEL: a surrogate over the `[CLASSIFY]`/`[TEXT_UTILS]`
bool/int/float constants, with immutable per-line CSVs as ground truth and `recategorize_from_csv.py` as the entry point.
Many comments same day: tooling design (`recategorize_from_csv.py` + `const_importance_sweep.py`), sklearn/Optuna sweeps
(400→1000→2000 trials), an ablation study + `greedy_backward_elimination.py`, the coverage-vs-marginal-effect insight,
the "delete all 15 rules" result identified as a **metric artifact** (refined to 9 droppable rules / 6 load-bearing),
plus GPT-5 and Opus 4.8 cross-reviews; commit `f9b5e35`.
- **#6 Starting points in the pipeline run script** — Opened by K4TEL (skip flags, mainly skip-text-extraction);
commit `e09fa9b` auto-tested implementation.

## 2026-06-25
- **#5** — Commit `b4bd545`: parameterized eight page-context smoothing thresholds (config-driven), removed the dead
`rule_short_fragment_noisy` + `CLEAR_BAND_WC_MIN`, and the legacy `CLEAN_PROSE_*` near-boundary constants; new sweep
output posted; further reviews from GPT-5.5, GPT-5 and Gemini DR Pro 3.1 (the "Survivor Bias" framing, refactoring
direction). Sweep search space now 36 parameters.

## 2026-06-28
- **#3 / #5** — Parameter-study coverage report relayed into the calibration loop (`n_scored=1,463`): **11 LOAD-BEARING
· 3 REDUNDANT-HERE · 0 DEAD** — every rule fired at least once. Redundant-here (fire but never decisive; kept,
entanglement suspected): `rule_allcaps`, `rule_garbage_density`, `rule_inverted`. Cross-backend-robust parameters,
ranked: `MOSTLY_READABLE_VALID_MIN`, `LOWPPL_CLEAR_MAX`, `CATEG_GARBAGE_DENSITY_HIGH`, `LOWPPL_CZECH_CLEAR_MAX`, `CZECH_CLEAR_GARBAGE_MAX`.

## 2026-07-02
- **#3** — DanaKriv calibration meeting (verified against `CTX199603106`, a Charles-Bridge archaeological report),
five findings: ① short domain abbreviations (`mm`, `Tb.`, `č.neg.`) Trash/Non-text → **Noisy**; ② short numbered
headlines/captions (`4. Literatura 5`, `Plánek č. 1`) Trash → **Noisy**; ③ all-caps single-word headlines (`LITERATURA`)
scored normally instead of Non-text; ④ Noisy↔Clear boundary **0.85 → 0.80**; ⑤ remapped lang score **always** 0.75/0.5
("the original lang score should not matter"). All five **committed**: `ffcfa48` (post-meeting logic edits, incl. the
`is_forgiven_headline` rescue) + `440a066` (`LANG_REMAP_ALWAYS` config switch).

## 2026-07-03
- **#3** — Calibration pass **shipped**: merged `test` → `main`, released **v0.20.1**; `data_samples/` result CSVs
re-baselined to the new logic (`6acbd94`); collection-wise **ARUP + ARUB result archives** (`307` suffix) shared
via FileSender for the **final review round**.
- **#4** — README documents the post-pass logic (0.80 boundary, forgiven-headline rescue, `LANG_REMAP_ALWAYS` switch);
a full annotator feedback cycle (07-02 review → v0.20.1) has now completed. Issue stays open pending team confirmation
+ the final review round's outcome.

## 2026-07-12
- Repo at **v0.20.2** — dependency bumps, shared `tests/test_para_licenses.py` per the hub template, fixed automatic
version reading (`_read_tool_version()`); license-parity drift enforcement now default via the renamed hub
`para-drift.reusable.yml`. No categorization-logic change.
- Digests/plans refreshed against the issue exports: **#2** `CATEG_NOISY_SCORE_MAX` corrected to **0.80**; **#3/#4**
updated from the stale "pending push" premise to the shipped v0.20.1 reality. Open #3 cases queued for a Czech-speaker
check: vowelless illusion (`WVL A` as Clear), ledger/table loophole (fragmented number lines ≈0.85), symbol cluster
(`At . O/wvi` at Noisy). NEXT: fold the final ARUP/ARUB verdicts into the next pass (or close); **#6** stays open
solely for practical full-collection verification of the skip/`--start-from` flags.

## 2026-07-17

* **#23 Consider finetuning NLP model for quality score assignement** — Opened by K4TEL: Proposes training a model
on the regression task (score 0.0-1.0) using FastText and Qwen 0.5B gold data. Existing data can be utilized by
manipulating `Clear` lines, auto-correcting `Noisy` lines, and using `Trash` and `Not-Text` lines as is. Empty
lines will be ignored. The goal is to produce a fine-tuned model smaller in size than the currently used Qwen 0.5B.

## 2026-07-22

* **#23** — The full offline tooling for the pipeline is drafted on the `test` branch under `tools/quality_model/`
with 75 model-free fast tests. It includes an end-to-end pipeline covering Phase 1 through 4: data corruption
(`corrupt.py`), dataset building (`build_dataset.py`), LLM/korektor auto-correction (`correct.py`), baseline
training (`train_baseline_gbm.py`), primary training on `distilbert-base-multilingual-cased` (`train.py`), and
evaluation (`evaluate.py`). The target model regresses the raw pre-clamp score along with an auxiliary category head.

## 2026-07-24

* **#31 Adaptation to other text inputs** — Opened by K4TEL: Seeks to adapt the code to process other text-containing
formats like JSON or XML, aiming to provide a `<format>-2-txt` extraction utility for different OCR engine outputs.

## 2026-07-25

* **#3** — K4TEL shared visualized results of the parameter optimization models run (from Issue #5) to showcase the
rating of importance in categorization.
* **#31** — Released `v1.2.1-beta`, which adds a draft of the JSON-2-TXT extractor. Implementation is complete
on the `test` branch: added `split_json_document()` to `page_split.py` to handle multiple JSON structures
(Family A, B, C); updated `json_stats_create.py` to derive file/page metadata from split filenames; integrated JSON
splitting into `run_pipeline.py`; and updated `README.md` and `setup/config.txt`. Tests achieved 41/41 passing coverage.

## 2026-07-26

* **#31** — Analysis flagged critical integration gaps and cross-repo architectural disconnects with `atrium-llm-enrich`.
While Issue #31 generalized the plain text producing path, the downstream contract `atrium_document.py` expects output
to be structured inside a shared `doc.json`. Outstanding issues include misstated code status in planning documents,
the absence of real OCR-engine sample data (only synthetic JSON exists), a missing `--force-single-page` function, and
a lack of end-to-end subprocess tests for the `--method json-keys` approach.

## 2026-07-28 – 2026-07-31 (partly reconstructed)

* Releases **v1.4.0-beta** (07-28, folding in @david-spacil's PR #32 categorization-logic contribution — the repo's
first outside-core-team PR) through **v1.4.1-beta** (07-31, GHA/`@v1` pin work) are tagged, but the commits under
those tags (`b25a175`…`9804c58`, including `e658586` "update GHA with ref to v1" and the Opus-authored
`docker`/`check_version.py` GHA overhaul also landing hub-side this same window) are **no longer reachable from
`test`/`master`** — a dangling-tag artifact of the same class #30's digest later documents explicitly ("lost with
that session's container"). The substance survived even though the commit chain didn't: `test` picks back up cleanly
at `86a35a0` (07-31) already carrying the completed GHA state (`docker-tool.reusable.yml@v1` present from this
commit on), and `atrium_document.py`/`atrium_document.schema.json` gain `doc_id`-aware handling as the shared JSON
contract keeps expanding ahead of any per-repo consumption logic.

## 2026-08-01

* **#37** — Pipeline invocation and dependencies updated for the upcoming JSON-2-TXT/`atrium_document` integration
(`4b70916`, `a6964b5`); issue logs refreshed. Released **v1.4.2-beta**.

## 2026-08-02

* **#37 JSON-2-TXT breaks downstream architectural contract** — Opened by K4TEL: the draft JSON-2-TXT extractor
from v1.2.1-beta (#31) predates the `atrium_document.schema.json` accretion model the ecosystem converged on around
07-31; must be refactored to ingest/mutate a shared `doc.json` rather than emit isolated plain text, and must add the
still-missing `--force-single-page` flag.
* **#37** — Implemented same day. Audited `test` HEAD before writing any code and found most of the "contract
migration" had already happened via #13's earlier `atrium_document.py`/`document_hook.py` work (Extraction/Accretion
split, field-ownership boundaries, `main()` already calling `write_document_block()`); the real gap was narrower.
Shipped `--force-single-page` as a tri-state CLI flag falling back to a `[EXTRACT].FORCE_SINGLE_PAGE_JSON` config key
(needed because `run_pipeline.py` invokes the script as a bare subprocess with no extra args); added
`tests/test_json_subprocess.py`, shelling out via `subprocess.run` for success, the flag, the config fallback,
malformed args, a missing input CSV, and partial/total corrupted-JSON failure; documented the previously-uncovered
`json-keys` extraction method in `README.md` (the only one of four methods without its own subsection). Pushed to
`test`; awaiting review and independent confirmation that `atrium-llm-enrich` can consume the output without an
adapter (no checkout of that repo was available in-session to verify directly).

## 2026-08-03 – 2026-08-06

* Hub template (`atrium_document.py` / `atrium_document.schema.json`) iterated three more times on `test`
(`01decdc`, `617a3fa`, `ea6f0b3` — the last alone adds 487 lines) as the shared JSON contract kept growing underneath
#37's already-landed implementation.
* **#37** — A further LLM-review round ("edits for LLM review+fix round by Opus", `f83a27a`) touched `page_split.py`,
`document_hook.py`, `json_stats_create.py`, `run_pipeline.py`, `alto_stats_create.py` and `README.md` on top of the
08-02 implementation; `ruff.toml` hardened (`07dcc9f`); two more `atrium_document.py` fix passes (`032fb43`) and a
version bump (`9b24fd0`) shipped as **v1.4.3-beta**.

## 2026-08-19

* GHA hardening: `release.yml`/`scheduled-smoke.yml` timeout/guard fixes (`aa8bc35`); a further Opus-reviewed round
adding `.coveragerc` exclusions, a repo `dependabot.yml`, and CodeQL/security workflow permission fixes (`6b23af0`);
one more `atrium_document.py` alignment pass with a new `tests/test_document_originators.py` (`2c81f9c`). Released
**v1.4.4-beta**.

## 2026-08-24

* **#30 (reopened)** — @david-spacil reopens after consulting @DanaKriv over the 07-29 batch: a class of lines she
flagged traces back to the same root cause the issue was originally closed on, concentrated in the 2000+-year
documents #30 is about.

## 2026-09-03

* **#30** — K4TEL and @david-spacil resume the calibration thread. Repo-side, `061bc70` unifies three previously-
diverged scoring code paths — the API service (`service/text_inference.py`), the standalone
`tools/recategorize_from_csv.py`, and the first-run pipeline (`classify_TEXT.py`) — into one algorithm; `24acaab`
aligns `docs/categorization_logic.md`/README/CONTRIBUTING; `25bc186` adds `tests/test_scoring_single_source.py`
(348 lines) to lock the three paths together going forward. Version bumped to **v1.4.5-beta**.

## 2026-09-04

* **#30** — Further back-and-forth with @david-spacil. `8fadeb9` ships short-line refinements ahead of the fuller
patch: `rule_domain_notation`, a narrow shape-based predicate for grid references, counts and abbreviation chains
(deliberately scoped to notation, not vocabulary), plus `apply_page_perplexity_blend()` groundwork.

## 2026-09-05

* **#30** — K4TEL responds in detail (09:00): `rule_domain_notation` now also exempts `rule_extreme_ppl`/
`rule_absolute_ppl` (perplexity-only convictions, agreed inverted on this population) but deliberately **not**
`rule_hard_sweep` — it needs `orig_lang_score < 0.45` as an independent second witness, since shape alone can't
separate capitalised dot-chains from real abbreviations (>50% false-accept either way on measurement).
`Bokalisace: B-XII-c` fixed via a closed label lexicon. `apply_page_perplexity_blend()`'s inert re-capping bug is
fixed (`apply_short_cap=False`) — it was re-scoring through `score_line()`, which re-applied `SHORT_PPL_CAP` and
pinned the blended value back to 850 before any rule ever saw it, so the blend could never actually move a category.
`fec8537`/`d823522` land the fix plus `tests/test_page_perplexity_blend.py`; `19433cb` cleans up configs/service/
requirements. New digest + plan committed for #30 (`cdcdf57`, `f698b7e`).

## 2026-09-06

* GHA: scheduled-smoke workflow timing fix (`94cf2f1`).

## 2026-09-07

* Confirmed live: all five GHA workflows now reference the hub's tagged **`@v1`** release rather than the mutable
`@test` ref (`docker-tool.reusable.yml@v1` on the current `Docker Build & Publish` run) — this closes the standing
cross-repo N8 finding from the hub's `project_state_3007.md` (07-30), which had found 45 live `@test` references
across the ecosystem including this repo's.
* `f4195c6` pins `service/requirements.txt` to the same version constraints as `setup/requirements.txt` — torch,
transformers, fasttext, numpy, lxml, fastapi, uvicorn and python-multipart were previously **unpinned** in the
service file, so an API-only install could resolve a different version than the batch pipeline for the same
package. A live instance of the "12-factor II" pinning gap the hub's cross-repo audit flagged elsewhere.
* Released **v1.4.6-beta**; dependabot batch-bumped scikit-learn/scipy/lxml/httpx2/bitsandbytes/fastapi/
python-multipart/matplotlib (#47); CI green on both `test` and `master`.
* **State**: 7 open issues (#2, #3, #4, #23, #30, #31, #37); #5 and #6 closed 2026-07-21/07-25. `test` and `master`
are identical at `cb235b5`. The two active threads are #30 (reopened, blocked on three questions to @david-spacil
before his PR can open — see `digests/30.digest.md`) and #37 (implementation shipped, blocked on independent
cross-repo confirmation from `atrium-llm-enrich`).

## 2026-09-08

* `1bd64d8` gives the service a deployable surface: a new **`api` Dockerfile stage**
(`EXPOSE 8000`, explicit `STOPSIGNAL SIGTERM`, `HEALTHCHECK` → `service/healthcheck.py`,
`ENTRYPOINT ["python", "service/text_api.py"]`), plus `ServiceState`, an in-flight middleware and
`serve_lifecycle` with a `/ready` endpoint in `service/atrium_service.py` (+246), and five `/ready`/drain
tests. Before this, the FastAPI app was reachable only via a docker-compose `entrypoint:` override on the
batch image, so no runnable API image was ever published for ARÚP/ARÚB to deploy.
* That stage shipped on a **push**, and `docker-build-smoke` is gated `if: github.event_name ==
'pull_request'` in the hub reusable — so nothing ever started the image. The first fork PR did, and it died
at import: `ModuleNotFoundError: No module named 'atrium_document'`. Launching a *script* puts
`/app/service` on `sys.path[0]` and leaves `/app` absent. `4139e93` adds the bootstrap above the
first-party imports and pins it two ways in `tests/test_service_entrypoint.py` — a `slow` subprocess test
reproducing the container's `sys.path`, and a cheap source-order guard, because ruff's import sorter is
what would undo it. **The probe still does not run on pushes**, so the fix is verified by unit test rather
than by a container start.
* `fdf35b1` + `d774ba3` land the SKOS controlled-label registry (`atrium_vocab.py`, +1,152, hub issue #51)
and keep `tests/test_atrium_vocab.py` out of ruff's reach — it is one of the eleven hub-canonical files
`para-drift` compares with `diff -u`, so a local reformat would break drift.
* Dependabot: `cb235b5` (setup-deps ×8, #47) and `2b7a400` (service-deps ×4, #49).

## 2026-09-09

* **Issue #30 — the blocking claim was falsified, in part.** Three rounds had concluded that separating
`oueussd` from `malakofauna` needs a lexicon. It does not: `detect_fused_words()` already returns 1 for
`oueussd` and 0 for `malakofauna`, and **gate 7 already reads it** — inside its `damage` term, behind
`and not structurally_clean`, where `structurally_clean = valid_word_ratio >= 1.0`. Since
`compute_valid_ratio` is shape-only (length ≥ 3, ≥ 70% alphabetic, no strange char, no mid-word
uppercase), it is 1.0 for every line in this population. The one witness that discriminates was being
suppressed by the one signal that cannot. What genuinely needs word knowledge is the narrower residue —
`malakofauna` against `edelite` — where nothing about either spelling is wrong.
* `693e1b4` acts on that: **`_has_shape_garbage_evidence()`**, four `SHORT_GARBAGE_WITNESS_*` constants,
and `SHORT_GARBAGE_WITNESS_ENABLE` — **off by default, and with no call site**, because the conditional it
would join is the one-hunk change still under review in PR #48.
*(Superseded: PR #48 merged as `070620f`, and the witness was wired into gate 6 as a second disjunct in the
D15 follow-up. It is still **off by default** — wiring and enabling are separate, and the flag waits on a
gold set. The "no call site" statement above describes `693e1b4` and is kept as the record of that commit.)* Measured 8/12 thread-reported garbage
reached at 0/21 false positives on real vocabulary and notation, and 0 across all 33 committed positive
fixtures. Two clauses were **deliberately not** reused from `detect_fused_words`: its `len > 14` test
(flags `Skelettmaterial`) and `_RE_FUSED_CONSONANT_RUN` (flags `vrstva`, `vrstvy`, `ctvrtek` — and
`vrstva` is the commonest noun in archaeological field documentation). Each refusal carries a test naming
its counterexample.
* Same commit closes four test-suite blind spots found alongside. `tests/test_smoke.py` was a **third**
hand-rolled scoring harness — feeding `categorize_line` the `LANG_SCORE_REMAP` cap instead of
`trust_lang_score`, and omitting `orig_lang_score` and `garbage_density` entirely, which left them at
`1.0`/`0.0` and silently disabled `rule_hard_sweep`, `rule_extreme_ppl` and the density branch of
`_has_strong_garbage_evidence`; it now goes through `_rescore_row`. Three **discriminating** golden edge
cases replace a pin that could not see the change under review (the old `short_garbage` case sets
`gibberish_present=True` *and* `valid_word_ratio=0.0`, either of which short-circuits the evidence
predicate to `True`). A swept **Trash-side** counterpart joins the existing clean-Czech sweep, which only
ever guarded one direction. And the ablation rule lists in `run_ablation_study.py` /
`greedy_backward_elimination.py` were stale from before the `penalty_* → rule_*` rename, so
`DISABLED_RULES` silently did not match and some rules were missing outright — neither list had any test.
* `5e669bb` fixes the tuner lane. `setup/requirements-sweep.txt` floors scikit-learn at 1.9 and matplotlib
at 3.11.1, and **both are published for Python ≥ 3.11 only** — on 3.10 the resolver finds nothing and
`run_optim_pipeline.sh` aborts on a wall of candidate versions that never mentions the interpreter. That
is now recorded as the measured reason the file had asked for, mirrored in `requirements-finetune.txt`, and
the script fails fast with the cause, the fix and a `SKIP_DEP_INSTALL=1` escape hatch. Separately, the
**Sobol backend was broken under numpy 2**: on a zero-variance objective SALib returns `np.array([0.0])`
from its estimators, and numpy ≥ 2 refuses to assign that into a scalar slot — a degenerate objective
surfacing as a dtype error two frames inside SALib. Reachable by default, since the sample corpus cannot
move most constants. Guarded with the `importance_skipped` convention `run_optuna_backend` already used.
* New `tools/short_garbage_witness_report.py` makes the witness measurable **before** it has a call site:
it reports, over any delivered `DOC_LINE_CATEG` collection, which lines the predicate reaches against the
category the pipeline currently assigns, and writes candidates with a blank `gold_categ` column for blind
annotation. It deliberately computes **text-only** predicates and never re-scores — a test source-inspects
it for `score_line`/`trust_lang_score` and friends, because reconstructing signals from stored columns is
the harness bug this repo has now fixed three times.
* Rule coverage regenerated on 2,171 lines: **16 LOAD-BEARING · 3 REDUNDANT-HERE · 3 DEAD**. Full table and
the diff against the stale 14-rule log in `tools/SWEEP_NOTES.md`. `rule_hard_sweep` holds at 94 fires;
`rule_allcaps` and `rule_garbage_density` move `REDUNDANT-HERE → LOAD-BEARING`; `rule_short_garbage`'s
decisives go 4 → 16. `rule_short_line` posts the first non-zero `clear_loss` (2) on record.
`rule_bigram_run` and `rule_vowelless` fired zero times — retirement *candidates* pending the full-corpus
run `RULE_COVERAGE.md` designates as authoritative, not retirements.
* **State**: 7 open issues. `test` `4017a76`; `master` `ebaec0a`, **4 commits behind** — every previous tag
is an ancestor of both branches, so a release syncs them first. `CITATION.cff` and
`setup/para_config.txt` both still read `1.4.6-beta`, and `check_version.py --require-tag` rejects a
mismatched tag, so the bump precedes the tag. #30's PR [#48](https://github.com/ufal/atrium-alto-postprocess/pull/48)
is **open as a draft** and unmerged: the shape witness therefore ships **inert**. Merging it flips the three
new golden pins to `Clear`, which is why they were written to be able to see it.

## 2026-09-20
- **#30** — **Stage 7 re-read against its own delivery**, rather than against the summaries written when it ran.
The thirteen CSVs and two logs attached to the thread on 2026-09-19 were pulled down and recomputed. Five findings
(S1–S5 in `digests/30.digest.md`); three overturn a decision cell in `plans/30.plan.md`, and all three were
refuted by evidence that was already inside the delivered logs.
* **S1 — D25 fails at full scale, and 07a is the run that refutes it.** The de-gemination cap was fitted to a
4.4× gap on the 822-document table (`ppole` df 35, every confirmed artefact ≤ 8). Over 113,100 documents the gap
is **1.17×** (229 against `ssuti`'s 195), and by *ratio* `ppole` is **fifth of seven** with four artefacts below
it. The constant is an ABSOLUTE document count, so it does not rescale with the lexicon: at the shipped `10` on
the full table the guard is right on **2 of 7** tokens instead of 7 of 7. Value deliberately unchanged — eight
tokens is not a population to fit a production threshold to. New `geminate_cap_scale_warning()` says so on
stderr; both tables pinned by tests; the portable signal (per-collection concentration) is stage 8c.
* **S2 — 07b is void, and it is the 07c bug one indirection in.** 07b and 07c produced *byte-identical* tables
for two unrelated constants, `KL` to five decimals included. `quality_word_set()` is a zero-argument
`functools.lru_cache`; `ab_constant_eval.py` runs both arms in one process; the `True` arm read the `False`
arm's cached `None`. `_DERIVED_FROM_FLAG` had fixed one *form* of flag-freezing (a module constant built at
import) and this was the other form, already in the tree. Fixed by `_CACHES_FROM_FLAG` in `override_constants()`
plus a **source-level guard test** that fails when a new zero-argument cache appears unregistered. D26 therefore
has no measurement at all — not a null one.
* **S3 — the 07f annotation pack is a re-cut of the witness queue, not a second population.** All four tabs join
back at 100%: 2,424 of the same 5,005 strings, 17,635 of the same 20,078 lines. H1/H2/H3 had been asking for the
same work three times. New `tools/build_annotation_sample.py` sizes the real ask at **293 decisions** — 93
census rows reaching 94.8% of at-risk exposure exactly, 200 sampled tail rows at ±6.9 points — with the sampling
frame written beside them, because a sample without its frame is 200 anecdotes.
* **S4 — the modal-dedup blast radius is 7 groups / 22 lines.** Of the 5,222 (document, string) votes behind the
queue, 5,200 are unanimous and 4,903 are a single line; 22 are contested and only **7** rest on a bare plurality.
And the cascade is *protective* here: cascade on, the witness breaks **1** line; cascade off, **3**, with the
baseline `Clear`-loss 55 instead of 40. H8 option 2 is now a production-wide change motivated by 22 local lines.
* **S5 — 07d already reports the adoption gate passing.** Both arms print `-> ADOPT-CANDIDATE` at 503 errors /
`Clear`-loss **40** / cost 0.2829 against shipped 513 / 40 / 0.2917. Every other account still reads the flag as
rejected on `Clear`-loss +1. It is also the third distinct figure for the same nominal config (42 → 41 → 40),
never root-caused. **Stage 8a** — one A/B over `SHORT_GARBAGE_WITNESS_ENABLE` on the stage-7 tree from one
output directory — settles both in one run, and needs no annotation, no GPU and neither collaborator.
* **Collaborator-facing docs**, written at B2+ English for readers who have not followed the thread:
`docs/issue30_annotation_guide.md` (@DanaKriv — the 293 decisions, how to read the evidence columns, and the two
questions that are not in the files) and `docs/issue30_review_request.md` (@david-spacil — the 503/40
sanity-check, the dedup decision costed on both sides, the 508 re-score, and the eight doubled-initial tokens at
full scale, which only he can label).
* **Stage 8 written and dry-run green**, as `issue30_stage8_job.sh` (cluster-side, like the stage-6 and stage-7
jobs — not a repo file). Eight stages: 08a the gold join plus the geminates' per-collection split (D30's
experiment, seconds, and it reads columns already in the table); **08b the decisive witness-flag A/B** that S5
says may already pass the adoption gate; 08c the same with the cascade off; 08d/08e the two void re-runs;
**08f the only stage that genuinely needs every document** — witness exposure, the annotation queue and the
dedup groups over BOTH archives; 08g the 293-decision ask built from that real queue; 08h opt-in, the
pre-cascade frame. The gold-scored A/Bs deliberately run on the 822-document gold corpus: `--gold-column`
scores only the annotated rows and `recategorize_dataframe` is per-document, so the collections would give the
same numbers 5.7x slower. Validated against a synthetic two-archive layout: seven stages OK, every stage SKIPs
on re-submit, `FORCE=<stage>` re-runs exactly one, a wrong archive path exits 2 before anything runs, and
deleting `_CACHES_FROM_FLAG` from the tree makes it refuse to start.
* **Three CLI gaps closed so stage 8 could exist at all (D31).** `--input-dir` on the witness report now
REPEATS, because "all of the collection documents" was not sayable: there is no common parent holding only
ARUP and ARUB, and a staging directory of symlinks **silently reads zero** —
`pathlib.Path.glob("**/*.csv")` does not follow directory symlinks before Python 3.13 and does not fail.
Verified on the venv's 3.11 and pinned by a test that will fail if a future Python fixes it. Also `--recursive`,
`--by-group` (the dedup's blast radius in the unit it votes in), and `--no-postprocessing` on the re-scorer so
the pre-cascade frame can be written rather than only scored.
* **S4 corrected by reading the implementation rather than the mechanism.** The modal dedup resolves with
`x.mode()[0]`, and `mode()` returns its tied values **sorted** — so a tie takes the alphabetically first
category and `Clear` < `Noisy` < `Trash`. **A tie can never demote to `Trash`.** Recomputed: of 5,222
(document, string) votes, 5,200 unanimous, 15 strict majority, 7 tie, and **0 bare plurality**. The vote
destroys **17 `Clear`** lines and rescues **31 `Trash`** ones, net **+14** in the cascade's favour. So H6/H8
option 2 — "stop a bare plurality demoting `Clear` → `Trash`" — is a **no-op**: the case it removes does not
occur. The earlier S4 figure ("7 groups / 22 lines") conflated ties with bare pluralities and did not check
where a tie lands.
* **State**: no categorisation change. Every flag involved still ships `false`, and the flag-off re-score of the
sample CSVs moves **0 categories**. Suite **1252 → 1288** passing, 0 failed, `ruff` clean. Stage 6 still
running; stage 8 written, validated and not yet submitted.

## 2026-10-05 — Alignment: digital-convert is its own repository, with eight formats
* Part of the hub's 2026-10-05 sweep of the eight ATRIUM repositories. Comments and docstrings here still placed
  digital-convert inside llm-enrich, and one said it reads only PDF and DOCX:
  * `setup/config.txt` (`SOURCE_ORIGIN`, `SOURCE_ORIGIN_BY_KIND`): digital-convert reads PDF, DOCX, ODT, ODS, XLSX,
    RTF, DOC and XLS since its v1.1.0-beta, so the `source`-only kinds are PPTX/ODP/EPUB/HTML/e-mail;
  * `text_split.py`, `text_util.py`, `setup/requirements.txt`: atrium-digital-convert, not llm-enrich;
  * `service/text_api.py`: the downstream `DROP_CATEGORIES` defect (V-1) was fixed on 2026-09-25; the docstring
    now says what the filter drops;
  * `text_formats.py`: four docstrings and comments name digital-convert as the owner of the mirrored thresholds.
    The file is vendored byte-identical into atrium-digital-convert, which takes the new copy and pin in the same
    round (push both; para-drift compares against this repository's `test`).
* No behaviour change: comments, docstrings and one config comment only.

  Files delivered in chat; pushed by the maintainer as `2464756`.

## 2026-10-13 — Shared modules re-vendored (atrium-project#51, atrium-nlp-enrich#41)
* `atrium_rocrate.py`, `atrium_vocab.py`, `atrium_document.schema.json`, `service/atrium_service.py`,
  `tests/test_atrium_rocrate.py` and `tests/test_schema_freeze.py` re-vendored from the hub:
  * the crate names AMČR/TEATER concepts by their source URIs, from `teater_category_ids`, and no longer mints
    `w3id.org/atrium/theme/<label>`;
  * the schema declares `enrichment.items[].teater_category_ids`;
  * the registry's theme maps follow keyword-extract's taxonomy;
  * the shared 502 text says when to retry.
* `service/openapi.json` regenerated (the record schema and its sha, the 502 description). No behaviour change, no
  release.
* **Checks:** the API-contract and vendored shared tests, 227 passed; spec current. The committed spec's
  `info.version` now reads `1.11.0-beta`, as `para_config.txt` does (it said `1.10.0-beta`; the release stamps it anyway).

  Files delivered in chat; pushed as `8dd601f`.

## 2026-10-15 — `PPL_BATCH_LINES` 128 → 32: the service fits a 24 GB card it shares (atrium-digital-convert#5)
* **Measured** by digital-convert's sample runs (`/describe` calling `/score_record` on the 15 AMČR records,
  177,473 lines, next to page-classification's 4 GB):
  * 128 lines, A40: a GPU peak of 23.3 GB;
  * 128 lines, A30 (24 GB): 36 out-of-memory allocations, 10 of them fatal. 1,280 lines in 6 documents were
    scored 99999, and only the `ppl_batch_lines` `skipped` note said so;
  * 32 lines, A40: a peak of 9.5 GB and no out-of-memory event. The categories and page bands match the
    128-line run on the same GPU type (1 line of 177,473 differs), and scoring takes about a quarter longer
    (301 → 374 s).

  Each failing allocation was one more copy of a batch's logits (lines × padded tokens × 151,936 × 4 bytes:
  4.1–7.75 GiB at 128 lines). `calculate_perplexity_batch` holds up to three such copies: `labels=`, the shift
  and its `.contiguous()`.
* **The default** is 32 in `tool_limits.py`, `.env.example` and `service/README.md`'s limits table: the three
  places `test_limits_contract.py` and `test_env_contract.py` compare. The stale text is fixed in
  `docs/text_inputs.md` and the `DOCUMENT_BATCH_LINES` comment.
  * The batch pipeline's `[CLASSIFY].BATCH_SIZE` stays 128, for dedicated GPU runs.
  * A `.env` copied from an older example still sets 128, and `/info` then reports source `env`.
* **Not changed:**
  * the spec (no limit defaults in it);
  * the version (the change ships with the next tag);
  * the logits copies. Fewer copies would lower the peak at any batch size: an issue to open.
* **Checks:** `test_limits_contract.py`, `test_env_contract.py`, `test_limits.py`, `test_openapi_contract.py`,
  `test_api_contract.py`: 78 passed. ruff clean.

  Files delivered in chat.

## 2026-10-16 — Production-readiness review: the API pre-filters, batch integrity, the category doc rebuilt (#5); v1.12.0-beta
* **Output identity:** thresholds, weights, word lists and the bodies of `determine_category`, `compute_quality_score`
  and `score_line` are untouched. Re-scoring `data_samples/DOC_LINE_CATEG` flips 0 lines; the `_gpt` sample flips the same
  5 lines on the previous code (distilgpt2 values under the Qwen-calibrated constants).
* **Service:** `_classify_lines` runs `pre_filter_line()` first, as `classify_TEXT.py` does: `Empty` and `Non-text` lines
  are answered with the batch fast-track values and never reach FastText or the model; the rest are scored on the
  repaired text with the submitted line as `original_text`. A page's mean leaves the placeholders out. One lock
  serialises the perplexity passes, the tokenizer use and the LayoutReader windows; `_note_perplexity` counts every line
  scored 99999; `GET /health?deep=true` fails without models; a JSON or text upload without `page` on a multi-page
  record is skipped with a warning; the paradata names the perplexity model and `layoutlmv3`; `/score_record` reads its
  caps from the configuration.
* **Engine, output-identical:** `calculate_perplexity_batch` drops the unused `labels=` loss and, on out-of-memory,
  splits the batch in halves and retries (99999 only for a line failing alone); checked with real torch on a tiny random
  GPT-2 (bit-identical values; 8 → 4 → 2 split the same). `constant_invariant_errors()` checks the band, perplexity-cap
  and weight relations at startup (service lifespan, `classify_TEXT.main`), not at import.
* **Batch:** per-document CSVs are written to `<doc>.csv.part` and renamed over the old file; `run_pipeline.py` returns 1
  when a stage aborted, `classify_TEXT.py` exits 1 on a lost GPU or when every document failed, `page_split.py` on a
  missing input directory. Config files are read as UTF-8. The Qwen-scale warning fires only at distilgpt2 scale.
* **Packaging:** `service/requirements.txt` lists pandas and tqdm; the Dockerfile's torch spec matches the requirements;
  the security scan targets the API image; `setup/setup_api_server.sh` fetches FastText at the Dockerfile's pinned revision
  and checks its SHA-256.
* **#5:** `docs/categorization_logic.md` rebuilt from the code (order of evaluation, the real pre-filter order, language
  tiers and which language number is read where, overrides with what blocks each, the four document passes, foreign-language
  lines and their known limits, worked examples generated from the test table, the invariants; the per-rule history kept as
  the Decision record). Two findings: `CATEG_NOISY_SCORE_MAX` (0.80) only clamps the stored score, since `Clear` and `Noisy`
  are decided by the valid-word ratio and damaged tokens; and the Czech-first heuristics treat clean German and English
  lines unevenly. `tests/test_categorization_walkthrough.py` (79) follows a line through every step and pins the known
  limits; README Step 4 is restructured; the setup commands no longer carry Markdown links.
* **Version `v1.12.0-beta`:** `CITATION.cff`, the `CONTRIBUTING.md` row, `setup/para_config.txt`, the spec's `info.version`.
  The spec's other changes are three descriptions. The tag, the FileSender run and closing #1, #2 and #5 are the
  maintainer's.
* **Elsewhere:** atrium-digital-convert's `service/README.md` names v1.12.0-beta as the `PPL_BATCH_LINES` 32 release;
  the hub's `docs_site/pipelines.md` names `classify_TEXT.py`.
* **Checks:** 2260 passed, 11 skipped, 2 xfailed (the torch parity test, `-m slow`, passes); ruff check and format clean;
  spec current; `check_version.py` agrees.

  Files delivered in chat.

## 2026-10-21 (round 2) — The agent-skill branch under its new name (atrium-project#77 C)
* `SKILL.md` is `atrium-ocr-postprocess`; the branch README's links and title follow the rename. The client retries
  a 502 only when it is not final and exits 1 on a usage error; `scripts/server.sh` waits for `/ready`.
  `service/README.md` is this repo's runbook (hub paths as links, the LINDAT frontend pointed at `test`); the
  standalone frontend is `test`'s.
* **Checks:** skill-validate steps 1–4a; drift check aligned with `test` `8a768ec`. Delivered as
  `atrium-ocr-postprocess-agent-skill.zip`, not pushed. `test` moved to `8a768ec` (issue exports only).

## 2026-10-21 (round 3) — Old issue numbers repointed; the skill branch carries data_samples/
* **Old atrium-alto-postprocess numbers, repointed** (22 lines in 12 files): `30.plan.md` / `30.digest.md` are now
  `3.*` (old #30 is #3 here), `23.plan.md` is `4.plan.md` (old #23 is #4), and the two `31.plan.md` references
  name atrium-alto-postprocess#31, whose plan stayed there. On `test` and, where the files are carried, on
  `agent-skill`. The headers of the #3 and #4 pairs carry the new numbers.
* **Dev logs:** the closed #1 and #6 pairs are removed; #3 (cited by the repointed references) and #5 (cited by #4's
  plan and digest) stay as records.
* **The agent-skill branch** carries `data_samples/` (71 files, 328 KB), which the image keeps as its configured
  defaults: the hub's `skill_ify.py` now keeps what `.dockerignore` lets into the image.


## 2026-10-25 (evening) — CONTRIBUTING links the two checklists; the documentation check in CI (atrium-project#79, #81)
* **CONTRIBUTING (atrium-project#79, #81):** the "Repository Documentation Management" section links the
  hub's documentation style guide and `ci_policy.md#changing-ci`, the questions a new or changed CI check
  answers, as the hub's CONTRIBUTING template does. Nothing else in the file changed.
* **The documentation check in CI (atrium-project#79 E):** Workflow Policy Lint runs the hub's
  `tools/docs_check.py` over this repository, advisory until the newcomer review, from the pin to the hub commit
  that carries it (atrium-project#72 step B). It passes today.
* **Quick start:** every endpoint, field, flag and sample file it shows exists at `v1.12.1-beta`, the release it
  names (a static check; running it needs Docker and the Hugging Face Hub or LINDAT).
* **atrium-project#81:** the release gate gets one clean dry run (`release.yml` dispatched on `test`)
  before the next tag.


## 2026-10-25 (night) — The hub's reusables by commit (atrium-project#72)
* **Hub by commit (atrium-project#72 E.4):** every hub reusable caller (8) and hub-action step (1) runs at
  `@18f06680dfb6…  # v1`; `para-drift` and `workflow-lint` read the hub at the same `hub-ref`, and the lint has
  `require-sha-pins: true`, so a caller or action left at `@v1` fails it. A hub change reaches this repository only
  through a pin move (`scripts/pin_hub_reusables.py` in the hub).
* **The documentation check (atrium-project#79 E)** comes with this hub commit: Workflow Policy Lint now runs
  `docs_check.py` over this repository, advisory.
* **#8:** the issue body's nine acceptance points were ticked on 10-24, the full-corpus rerun included; the
  plan and digest say so. The columns ship with the next release.

---
_Timeline index refreshed 2026-09-09 against live `test`/`master` HEAD, the current release list, open-issue state
via the GitHub API, and the refreshed `30.digest.md`/`37.digest.md`; 2026-09-20 entry appended from the stage-7
re-read (v1.5.0-beta is now the current tag). Nothing removed from the issues themselves
(per hub #29); this file is a derived reading aid in `agent_dev_logs/`._

## 2026-09-21
- **#30** — **Stage 8 delivered and read against its own delivery.** Eleven CSVs and `logs8.log` pulled
down from the thread and recomputed rather than read from the summaries written when they ran. Fifteen
findings (T1–T15 in `digests/30.digest.md`); four questions settled, one defect found in the delivery, and
two findings made earlier in the same read corrected by re-measuring them properly.
* **The A/Bs settle four things.** **08b** — the run stage 8a was written for — is the paired A/B over
`SHORT_GARBAGE_WITNESS_ENABLE` itself: errors 513 → 503, `Clear`-loss **40 → 40**, cost 0.2917 → 0.2829,
fixes 12 / breaks 2, exact McNemar **p = 0.01294**. **The adoption gate passes**, and the 42 → 41 → 40
drift that has never been root-caused resolves to 40 in *both* arms of one run — it was between trees, not
within a measurement. **08c** (cascade off) rejects on `Clear`-loss 55 → 56, so `apply_document_postprocessing()`
is what makes the witness adoptable. **08d** kills D26: `QUALITY_VOCABULARY_ENABLE` is 212 fixes against
**540 breaks**, `Clear`-loss 40 → **180**, p ≈ 7.8e-34 — it buys 78.3% `Trash`-recall by destroying 13.8% of
all gold `Clear`. **08e** closes D27 as a genuine null (5 fixes / 5 breaks, p = 1) rather than void.
* **08a inverts D30 rather than merely failing it.** The per-collection concentration experiment — an
artefact belongs to the scanner that made it, an abbreviation is a convention and should appear in both —
returns `ppole` at **3 ARUP / 226 ARUB**, the *most* collection-concentrated of the eight tokens, with every
confirmed artefact less concentrated. The abbreviation looks more like an artefact than the artefacts do,
because it is a convention of one institution's 2010s forms. Neither ratio, nor absolute document frequency,
nor per-collection concentration separates the classes; the de-gemination guard has no portable signal left
and the remaining choice (keep it fitted to one table, or set it to `0`) is @david-spacil's.
* **08f retires H6 option 2 on a corpus-wide denominator.** 61,682 (document, string) groups over both
archives: 61,359 unanimous, 143 strict majority, 180 tie. The cascade rescues **305** `Trash` lines and
destroys **24** `Clear` — net **+281 in its favour**, a wider margin than the 31-against-17 S4 measured on
the small queue. Groups option 2 would change: **0**. The `mode()[0]` tie-break stays alphabetical and
load-bearing — `Clear` < `Noisy` < `Trash`, so none of the 180 ties can land on `Trash`.
* **T1 — the defect, and the reason stage 9 exists.** **08f and 08g were run with the lexicon off.**
`setup/config.txt:199` says the witness and the table are one decision and the witness never ships shape-only.
The proof is in the queue rather than a missing log line: `ppole` is document frequency 229 at full scale,
above the geminate cap of 10, so `_has_vocabulary_support()` already exempts it and a lexicon-on queue
**cannot contain it** — yet it is the largest row in the delivered one at 15,466 lines. Estimated from 08g's
own `token_status`, **73.1% of the at-risk exposure (26,868 of 36,744 lines) is exempt** once a table is
configured, leaving 9,876 lines / 7,433 strings. The 592-row census then settles **30.7%** of the real
population rather than the advertised 82.8%, because the survivors run 1.33 lines per string and are 93.7%
singletons — there is no head left to take a census of. **The delivered ask should not go to @DanaKriv until
it is re-cut.** 08b–08e are unaffected: they are gold-scored against the 2,064-line sidecar and their logs
carry the geminate-scale warning, so the table was configured for them.
* **T4 is the most direct measurement of this issue's actual title anyone has made in it.** 65.9% of at-risk
exposure sits in 2010-or-later documents and the 2010s carry the highest at-risk rate of any decade (49.1%),
while the clause mix inverts across that boundary: pre-2010 is `vowel_run` 76%, 2010+ is **`initial_geminate`
66%** — and **96.1% of those 2010+ geminate lines are `ppole`**. The modern half of the archive is a different
document genre (structured excavation forms with short field values), and the rule that fires hardest on it
fires almost entirely on one legitimate abbreviation. MTX is ARUB and CTX is ARUP (`ppole` 15,662 MTX / 11 CTX),
and `ppole` has a date: 2 lines in the 1990s, 45 in the 2000s, 13,144 in the 2010s.
* **T9 — `Trash` is answering two questions.** 76.9% of witnessed `Trash` lines carry no repeated-character
run and no unusual glyph; `http://www.arub.cz` is stored `Trash` on 5,309 lines while being correctly
transcribed and perfectly legible. Under the definitions in use (`Trash` = nobody can read this) that is a
mislabel — legibility and usefulness are different axes, `Non-text` already exists for the second, and it is
not being used for it. Stated before annotation starts, because an annotator applying the definitions as
written will call that URL `Clear` and nobody will know whether the metric moved because of the annotator or
the definition.
* **D32/D33/D34 — three predicate questions, one defect, and two of them were this read's own mistake.**
`Lepus europaeus`, `Mammalia indet.` and `Triticum monococcum` all convict on the shipped predicate — **with
no lexicon configured**, which is T1's mistake applied to my own findings. Re-measured with a table armed at
the real full-collection frequencies, every one is already exempt through `_has_vocabulary_support()` (D14),
so **D32 is not a predicate gap and nothing was changed**; a generic "capitalised genus + lowercase epithet"
exemption was drafted, measured against the corpus, and **rejected** because it also matches `Chenopoaium
hycnaum`, `Loua (oxkuku` and `Laaid. bazic 64999/`. **D33 is real and is fixed**: boilerplate URLs are attested
by repetition, but a citation quoted once can never be attested by a document-frequency table — 144 such lines
survive a configured lexicon, and `is_domain_notation()` now recognises the shape with **0 misses on the 144 and
0 false positives against the other 7,289 at-risk survivors**. **D34 is measured and left alone**: `Kaukasus`,
`Hallstatthaus` and `Schuhleistenkeilbruchstueck` are real, unattested and convicted by `low_variety`, and no
length, ratio or case-shape cut separates them from garbage of the same shape (`vodovod`/`PSSPPOP` are both 7
letters at ratio 0.43; `VODOVOD`/`PSSPPOP` are both ALLCAPS). Retuning from two named words is what D25/D30 did
with the geminate cap and what 07a then refuted at scale, so it is named, pinned debt instead.
* **Stage 9 specified** in `plans/30.plan.md`: **9a** re-runs 08b/08c on the post-D33 tree with the base
configuration *printed* (T1 cost a delivery because a configuration had to be inferred from which warnings
appeared); **9b** is the exposure pass 08f should have been, with `SHORT_GARBAGE_LEXICON_PATH` set; **9c**
re-cuts the ask from the 9b queue at `--strong-df 113` rather than 10 (90% of the delivered recoverability
evidence is `edit1`, at a threshold 08g's own log calls too permissive); **9d** re-measures the dedup groups
on that queue. None needs a collaborator, a GPU or a new label.
* **Collaborator-facing docs updated**, plus a new shared one: `docs/issue30/issue30_corpus_profile.md` —
what the full-collection pass says about the archive itself (the telegraphic register the vocabulary veto
destroys, the two collections, the 2010s form genre, Latin taxonomy, the excavator's own name, footer URLs)
and what follows for quality categorisation. `issue30_annotation_guide.md` and `issue30_review_request.md`
rewritten around the stage-8 answers; `annotation_ask_README.md` and the delivered `census.csv` / `sample.csv` /
`frame.json` replaced with the stage-8 set, carrying the T1/T2 caveat on their own sizing.
* Suite 1,288 → 1,290 passing, 0 failed, `ruff` clean.

## 2026-09-22
- **#30** — **Stage 6 delivered (87h) and read against its own delivery. R3 is closed**, and the
delivery contains three instrument defects, one of which nominated this issue's own feature for deletion.
Eight findings (U0–U8 in `digests/30.digest.md`).
* **R3 closed.** Every `DEAD` / `LOAD-BEARING` / `clear_loss` verdict this issue ever quoted was scored
against the pipeline's own output; all 23 rules are now scored against the 2,064-row gold sidecar.
**Baseline gold `Clear`-loss reads 40 — the same number 08b reports, from a separate job with a different
tool.** First cross-run consistency check this issue has had, and it passes.
* **U1 — the sweep nominated `rule_short_garbage_witness` for retirement.** `fire_count == 0`, so
`_classify()` returned `DEAD`, whose docstring reads "unreachable dead code [that] can be permanently
deleted ... because deletion provably changes nothing". It is not dead, it is **switched off**:
`_fire()` sits behind `SHORT_GARBAGE_WITNESS_ENABLE`, which ships false, so the count is zero on any
corpus. 08f had measured the same predicate at **100,824 lines** and 08b had flipped the flag and passed
the adoption gate (p = 0.01294). `RULE_COVERAGE.md` called `fire_count == 0` the "config-**independent**"
retirement criterion — the false word the whole criterion rested on — and the tool **exits 1** on any
`DEAD` rule, so a flag that ships off makes the instrument fail a pipeline driver.
  **It was known twice, in places the artefact does not carry.**
  `tests/test_pipeline_parity.py::UNREACHABLE_RULES` had the taxonomy ("unreachable BY CONFIGURATION"
  vs gate shadowing) in a test no tool can read; and `issue30_stage6_job.sh`'s own epilogue says it in
  plain words — but prints to the SLURM `.out`, not into `06_coverage.log`, which is what `tee` captures
  and what gets attached to the issue. The delivered artefact carries "safe to retire" unqualified.
  **Fixed as D35**: `text_util.CONFIG_GATED_RULES` maps rule → gating flag beside the flag itself,
  `_classify()` gains a fourth class `INERT` consulted *before* the zero branch, `INERT` is excluded
  from the exit-1 set, and the criterion in `RULE_COVERAGE.md` gains the matching clause. The gate is
  read only when the count is zero, so a gated rule that somehow fires is still reported — a flag must
  not hide a real finding. Reproduced live on the smoke fixture both ways.
* **U2 — neither `DEAD` rule is retirable.** `rule_mid_uppercase` is unreachable by gate shadowing
(9d behind 7), already in `UNREACHABLE_RULES`. And the class is sample-sensitive in fact, not just in
principle: the 2026-09-09 sweep (1,471 scored lines) called `rule_bigram_run` and `rule_vowelless` DEAD
too; at 4,886,492 scored lines they fire **52** and **1,086**. Two of three verdicts were sample
artefacts, exactly as `SWEEP_NOTES.md` warned. Recorded in the retirement criterion as a measurement.
* **U3 — seven rules score better on gold when removed, and five of them are noise.** The report carries
**no significance testing at all** — no McNemar, no effective-n; `evaluate_dataframe`'s
`return_correctness` mask is left `False` by both `_loo_metrics` calls, and the repo's exact-McNemar in
`ab_constant_eval.py` is never reached from here. Calibrating on the same 2,064 rows (08b: +0.0171 over
10 net-corrected rows ≈ **0.0017 macro-F1 per gold row**), five of the seven move **less than one gold
row**. Only `rule_short_line` (≈4) and `rule_trailing_fill_rescue` (≈1.3) clear the floor, and both
*cost* `Clear` lines when removed. Nothing in that column is actionable as a retirement.
* **U4 — `rule_short_garbage` destroys 7 of the 40 gold `Clear`-losses.** `rule_short_line` protects
**31**, `rule_reference_floor` protects 10, `rule_hard_sweep` destroys 2. The 40 the flag decision has
turned on for two months is partly the product of the rule the witness was built to narrow — a number
nobody has had before.
* **U5/D36 — `gold_clear_loss` is an absolute count printed beside a delta.** Twelve rules report
exactly 40; that is the LOO arm's absolute figure, not twelve rules each destroying 40. The baseline was
computed by the same pass (`baseline_vs_gold`) and discarded. Now emitted as `gold_clear_loss_baseline`
in the JSON and the table, at zero extra cost.
* **U6/D37 — `decisive_cascade` is not the cascade a rule's removal sets off.** There is no
all-rules-on / smoothing-off baseline pass anywhere in the tool, so `decisive_line` carries the whole
smoothing footprint. The two zero-firing rules expose the floor: both read `decisive_line = 165,482`,
`decisive_cascade = −165,482`, netting zero — **165,482 is the smoothing footprint itself**, sitting
under every other row. Corrected in the docstring, the table label (now `smoothing residual`) and
`RULE_COVERAGE.md`; the missing fourth pass is recorded as an option, not proposed.
* **U7 — one row is already stale, and the first attempt to size it was circular.** Stage 6 ran before
`d4b9973` landed D33, so its `rule_domain_notation` row is pre-D33. Comparing the predicate before and
after D33 over the stage-8 witness queue gives "0 before, 8,082 after" — **a tautology**: every line in
that queue is there *because* pre-D33 `is_domain_notation()` returned False for it. Read the other way
it does say something real — D33 removes 8,082 lines (808 distinct strings) from the witness-reachable
population — but the corpus-wide effect is unmeasured. Caught before it was written down as a finding.
* **T1 upgraded from inference to confirmed.** `issue30_stage8_job.sh` settles the stage-8 finding
directly: `08b_witness_flag_ab` and `08c_witness_flag_perline` both set
`ATRIUM_TEXT_UTILS_SHORT_GARBAGE_LEXICON_PATH="$LEXICON"`; `08f_exposure_full` sets no `ATRIUM_*` at all.
**The gold-scored A/Bs arm the lexicon; the one stage that measures the population does not.** 08g then
passes `--lexicon` for its evidence columns but inherits 08f's queue, so the ask carries the lexicon-off
population regardless.
* **Stage 9 updated** with **9e**, and 9b sharpened to a one-line change: add
`ATRIUM_TEXT_UTILS_SHORT_GARBAGE_LEXICON_PATH="$LEXICON"` to the 08f stage command, delete
`$OUT/08f_exposure_full.ok` and `$OUT/08g_annotation_ask.ok`, re-submit — the `stage()` marker contract
re-runs exactly those two (~1h). 9e is **not** recommended as a full 87h re-run: it would refresh one
stale row and a classification D35 already corrects, and `issue30_stage6_job.sh` is explicit that arming
the witness flag must be a separate job (it refuses to start otherwise).
* Suite 1,290 → 1,297 passing, 0 failed, `ruff` clean. An existing test caught the new class correctly
(`test_run_coverage_smoke` enumerates the valid class set) and was updated rather than worked around.

## 2026-09-22 (second entry)
- **#30** — **Stages 9b/9c ran: the exposure pass and the annotation ask were re-cut with the vocabulary
lexicon armed.** The configuration `setup/config.txt` says the witness only ever ships in. Same corpus,
same 56,599,631 lines read. Twelve findings (V0–V11 in `digests/30.digest.md`); the ask landed on `test`
as `d9c41a5` and **the hold on @DanaKriv's request is lifted**.
* **V1 — T1's estimate was low, in the direction it keeps being low.** T1 put the exempt share at
**73.1%**; measured it is **82.1%**. At-risk falls from 8,529 strings / 37,555 lines to
**5,563 / 6,714**, not the projected 7,433 / 9,876. Nothing that followed from T1/T2 changes sign — the
ask still had to be re-cut and still came out smaller — but every estimate this issue has made of how far
`_has_vocabulary_support()` reaches has been too conservative, and that is worth carrying forward.
* **V2 — D33's corpus-wide effect is measured, for free, and it is a floor.** Both runs read the same
lines; in-scope moved **7,493,429 → 7,477,924**, so **D33 removes 15,505 lines from the witness's scope**.
Sound only because D33 is the *only* change to the three scope vetoes between the runs. The production
figure is larger, because the witness's scope also demands `word_count <= 3` and `rule_domain_notation`
does not. **This falsifies the `unreleased` release row's "no categorisation change"** — rewritten, and
the release is a minor bump.
* **V3 — the witness is one clause with three small companions.** `vowel_run` is the **sole** reason for
**4,305 of 6,668 at-risk lines (64.6%)** and is the least discriminating of the four (79.8% agreement with
the pipeline's existing answer, against `triple`'s 97.9%). 93.7% of at-risk strings satisfy exactly one
clause, so the attribution is clean rather than a slice.
* **V4 — the at-risk head is no longer the archive's own vocabulary.** `ppole`, `ARCHAIA` and the Latin
taxonomy are all exempt now. What is left is **`Dauerleihe`** — German for *permanent loan*, **286 `Clear`
lines**, scanned perfectly — plus `J. Vysoean`, `Dated=Dated (relatively)` and `FEUILLETON.`. The
mechanism generalises: the lexicon is built from the archive's own text, so it protects what the archive
says *often* and offers nothing to a word that is correct but rare *here*. Third appearance of the same
failure, through a third door, and the first where it lands on a language rather than a register.
* **V5 — there is a lever, and it is not adopted.** `SHORT_GARBAGE_WITNESS_VOWEL_RUN_MIN` 3 → 4 is
estimated to cut at-risk exposure **56.6%**, sparing every correctly-read item in the head while keeping
the `OUUITN`/`OUOISP` page-stamp family and `eaual to:`. **Estimate, not measurement** — it applies the
clause's regex to the delivered text rather than running `shape_garbage_clauses()` — and it is not
gold-scored, so 08b's adoption gate does not cover it. Fitting a threshold to four nameable words is
precisely the D25/D30 mistake; it becomes stage 10a/10b, both local and cheap.
* **V6 — H6 option 2 is closed by measurement.** Blocking a bare plurality from demoting `Clear` →
`Trash` changes **0 groups and saves 0 lines** corpus-wide. The cascade is a net rescuer by **+41**
(51 `Trash` lines lifted, 10 `Clear` lines pulled down) — the sign flipped relative to the 822-document
queue, where it was 31 against 17. The alphabetical tie-break is still load-bearing and still undefended
by a test that names it, but decides 17 groups now rather than T14's 180.
* **V7 — none of the eight doubled-letter tokens is in the queue.** Zero rows of 42,853. Three carry
Czech diacritics and could never be in scope; the rest are exempt by document frequency. § 4 of the
review request stops blocking the ask and becomes a question about the de-gemination guard alone (D40).
* **V8 — two reconciliation gaps, recorded rather than chased.** 08f writes 42,853 distinct strings and
08g's queue reports 42,248; 08g's at-risk is 5,563 / 6,714 against 5,695 / 6,668 recomputed from its own
CSV. 2.3% of strings, 0.7% of lines, no conclusion affected — **but 18.1% is quoted to collaborators
against a denominator that cannot be reproduced from the delivered files**, so the ask README says so.
* **V9 — 18.1% is 15.9% once the controls come out.** 39 of the 157 census rows (149 lines) are
`confirms_trash` checks whose label cannot move a decision. The arithmetic closes: 5,563 − 118 = 5,445,
exactly the frame's string total. And the instrument has changed character because the population did:
**95.7% of at-risk strings occur exactly once**, the top 500 settle 12.5% of witnessed lines, so the
census keeps only 60 frequency rows and the 200-row sample carries the estimate. 357 decisions cover
**516 distinct spellings** — `Dauerleihe` alone folds 24.
* **Release prepared as `v1.6.0-beta`**, not a patch, because of V2. `CITATION.cff` and
`setup/para_config.txt` bumped together; `check_version.py` agrees with and without `--tag`.
* **Collaborator documents refreshed for the round with @DanaKriv and @david-spacil**: the ⏸️ notices
removed from `annotation_ask_README.md`, `issue30_annotation_guide.md` and `docs/issue30/README.md`;
§ 0 / § 3 of `issue30_corpus_profile.md` rebuilt on the lexicon-on figures with the old table kept and
labelled; a new § 7 in `issue30_review_request.md` putting the vowel-run trade to @david-spacil, whose
judgement about this material decides it. Re-measured after editing: median sentence 11.5–16 words,
sentences over 35 words 0.0–3.7%, no unglossed jargon.
* **One correction inside the collaborator documents.** The previous revision told @DanaKriv that
`Dauerleihe` was protected by the dictionary. It is not — it is the single largest item at risk. Fixed
where it appeared.
* Suite 1,333 passing, 0 failed, `ruff` clean. Documentation-only change plus the version bump.

## 2026-09-22 (third entry)
- **#30** — **@david-spacil answered the review request in full**, section by section, without
waiting for the tag. Four items close. **Two of them close by correcting us**, and both corrections
are of things this repository had already measured and then read past — not of things it could not
see. Six findings (W1–W6 in `digests/30.digest.md`).
* **W2 — `ssuti` / `ssutí` / `ssutě` are an old spelling of *suť*, not scanning errors.** The
doubled-letter split is **four legitimate against four damaged**, not one against seven. Corrected in
six places. The negative result survives and gets a better reason: the per-collection table was read
as an inversion (*the* legitimate token being the most one-sided of the eight), and it is not one —
**both kinds of real language are house conventions, one per institution** (`ppole` is ARUB's at
3/226, `ssut*` is ARÚP's at 152/43), while the four real errors are small and split across both.
Concentration separates *institutions*, and each institution has its own vocabulary. It also sharpens
the ratio table: the "genuinely empty gap from 2.60× to 4.66×" that
`SHORT_GARBAGE_LEXICON_GEMINATE_MAX_DF` is fitted to has real language on **both** sides of it.
* **W3 — D40 resolves: the de-gemination guard comes out.** *"if the dictionary already covers all
eight, it looks redundant – no objection to dropping it."* V7 is the measurement that says it does —
zero of 42,853 queue rows carry any of the eight. Stage **11c**; not changed in this pass, because
this pass was the reading.
* **W4 — T9 resolves in favour of legibility.** `Trash` = illegible; legible is `Clear`; easily
decipherable is `Noisy`; **regardless of usefulness**. Pending @DanaKriv. So `http://www.arub.cz` is
`Clear` and D33 left it one step short at `Noisy`. **And it explains the gold set for the first
time**: he could not tell `Non-text` from `Trash` without the page image, so he labelled only three
categories — which is why the sidecar carries 45 `Non-text` rows against 1,302 `Clear`, an asymmetry
visible in every class-support table this issue has printed and never accounted for. One thing it
resolves in the code's favour: the root `README.md`'s `Trash` row ("re-processed by another OCR
tool") matches his answer exactly, so only the legibility half of the two descriptions needed
reconciling. **D43.**
* **W5 — the vowel-run clause is the right rule at the wrong scope, and V5 mislabelled two of its
own examples.** `J. Vysoean` and `B/ POSTKRANIAINY SKELET:` are scanning errors, not correctly-read
text — **V4's own table said so and V5 contradicted it two sections later**. Corrected in place: the
honest trade at min=4 is **299 confirmed-good lines spared against at least 226 confirmed-bad ones
released**, not the clean rescue V5 described. His direction is better than the threshold: a
three-vowel run is a fact about Czech phonotactics, so gate the clause on the detected language.
**Cost checked rather than assumed** — `lang`/`original_lang` exist per line, but
`determine_category()` takes only `lang_score`, `orig_lang_score` and `is_upright_czech`, and that
last reduces to a Czech word-list hit on this population, which both `Dauerleihe` and the damaged
`J. Vysoean` fail. Signature change plus its own A/B. **D44**, conditional on sizing it first.
* **W6 — the consequence nobody asked about.** He annotated the gold sidecar *before* discovering
`ssut*` is real language. If any of its 2,064 rows is an `ssut*` line labelled `Trash`, that row is
now wrong — and it is the sidecar `Clear`-loss **40** is measured against, the number the adoption
gate turns on. Exposure is small (1,667 `ssuti` lines in 56.6M, over an 822-document gold corpus),
which is exactly why it should be *seen* to be zero rather than argued to be. **Stage 11a**, and
until it runs, 40 carries an unquantified asterisk.
* **Stage 11 added** (11a gold check · 11b `lang` distribution of the queue · 11c guard removal ·
11d language gate · 11e reconcile the five category descriptions), and stage 10's *reading* updated
without touching the running job: 10b's spared set is a mixture rather than a rescue list, and 10c's
overlap with the delivered ask is how the mixture gets quantified.
* Also fixed: § 8 of the review request still numbered its sub-items 7.1/7.2/7.3 after the section
was renamed, which is why he had to write "§ 8 (item 7.1)".
* Documentation only. Suite 1,335 passing, `ruff` clean.

## 2026-09-22 (fourth entry)
- **#30** — **Stages 10d and 10e landed, and the post-tag work went in after `v1.5.1-beta`** — first as ten commits on `claude/great-pasteur-65xjgw`, then onto `test`/`master` as `5b27900` and `0c30517`.
Everything new ships OFF; re-scoring `data_samples/DOC_LINE_CATEG` changes 0 categories at every
step. Suite 1,335 → 1,418 passing, `ruff` clean.

**Measurement (digest X1–X6, Y1–Y4).**
* **10e — the adoption gate passes on the post-D33 tree**, which is the run stage 9a was owed:
errors 513 → 503, cost 0.2897 → 0.2810, `Clear`-loss 38 → 38, `Trash`-recall 12.2% → 18.9%,
fixes 12 / breaks 2, exact McNemar **p = 0.01294**. Stage 9a closes.
* **10d — a global `VOWEL_RUN_MIN` of 4 is dead.** The gate is indifferent (errors +0, cost +0,
`Clear`-loss +0, fixes 2 / breaks 2, p = 1) and both secondary measures move the wrong way
(macro_f1 −0.0020, `Trash`-recall 34/180 → 32/180). Written into the plan as "a regression guard
rather than the decision"; it was the decision.
* **`Clear`-loss is 38, not 40**, and 10e shows it is 38 in BOTH arms where 08b had 40 in both of
its own — a flag-independent shift, which is the shape D33 predicts and not one the witness can
produce. Corroboration, not proof; the cheap confirming check still stands.
* **The witness's only two errors on gold are 10d's two fixes** — the same two lines from the two
sides of the `vowel_run` clause. So everything it gets wrong is the one clause @david-spacil
identified, on the one kind of text he identified, and nothing else it does is in dispute.
* **The language split's effect is computed, not guessed (Y4).** Both breaks are `vowel_run`-only
and so are exactly two of the twelve fixes; the other ten fire `triple`, `initial_geminate` or
`low_variety`. Likely outcome **11 fixes / 1 break** — errors 503 → 504, `Clear`-loss 38 → 37. It
trades a gold-`Clear` error for a gold-`Trash` one, improving the composition and not the count,
**and the adoption gate as written rejects any +1 on errors.** The gate needs the argument, not
the split.

**Code, all shipping off.**
* **D40 — the de-gemination guard removed**, owner-approved. Probed before and after on a
full-collection table: it withdrew attestation from exactly two of the eight tokens, and neither
can be convicted either way (`jjámy` carries a diacritic, `oobjekt` is a doubled vowel the
consonant clause never matches). Live reach was nil, not small.
* **D43 — `DOMAIN_NOTATION_CATEG`**, a category NAME in config rather than a switch, because this
line has had three answers already. Every address the pattern catches gets it, and the rule runs
first in the cascade. Ships empty.
* **D44 — the vowel-run language split**: 3 vowels outside `deu,fra`, 4 anywhere. `lang` plumbed
through `determine_category()` / `categorize_line()`; `classify_TEXT` passes the RAW
`original_lang`, never the remapped `lang`, which `remap_lang()` rewrites to Czech.
* **The dedup tie-break pinned on `apply_document_postprocessing()` itself.** It was only ever
tested against the offline tool's copy of the vote.
* **`setup/word_lists.txt` — the hand-maintained word lists.** Eight lists migrated in (three from
`text_util.py`, five from `setup/config.txt`), plus **`[allowed]`**, the open-class layer that
never existed: every list the code carried was closed-class, the open-class vocabulary lived only
in `tests/`, and `SHORT_GARBAGE_LEXICON_PATH` ships empty with no frequency table anywhere in the
repository. A listed token is not debuffed in the quality score; reach beyond that is deferred to
@DanaKriv and @david-spacil. Ships empty, candidates commented.

**Four things found by doing the work, each contradicting something written first.**
1. **A test can fail by passing.** `test_the_ratio_can_be_disabled` stayed green after D40 because
`override_constants()` gates on `hasattr` and silently ignores a deleted constant. Deleted, not
kept — and it means re-running the `GEMINATE_RATIO 4.0-vs-0.0` A/B would "confirm" the removal
with a vacuous null. D28's third instance.
2. **The first URL route claimed a separation the code cannot make.** Its own test showed
`detect_fused_words` fires on the address SHAPE, correct and damaged alike, and that
`e-mail: officeauappmost.cz` already reads `Clear` without any new route.
3. **Three of eleven word lists could not migrate** — `ACADEMIC_TITLES` is matched
case-sensitively, `METADATA_MARKERS` carries load-bearing trailing spaces, `LDL_ALLOWED_FOLLOW` is
punctuation. Documented in `config.txt` where an editor will look.
4. **The migration nearly removed the override path**, caught by
`test_tier1_key_roundtrip_from_alternate_config`. Precedence is now layered: config/env, then
file, then in-code default.

## 2026-09-22 (fifth entry)
- **#30** — **Stages 10f and 11 finished, and with them the measurement programme this issue has
run since July.** What remains is decisions, not runs. Stage 11 was three joins over the gold
corpus — minutes, no re-score — and it answered every question stage 10 left open. Digest
§ "Stage 10f + stage 11" (Z1–Z6).
* **10f — per line, the witness FAILS its own gate.** `Clear`-loss 53 → 54 with the page cascade
disabled, and the tool prints REJECT; with the cascade (10e) it is 38 → 38. That reproduces 08c,
so it is confirmed twice: **the document-level dedup is a PRECONDITION for the witness**, not a
refinement. @david-spacil's § 2 answer — keep the step — is load-bearing for the flag decision.
* **11a — W6 closes.** Zero gold rows carry `ssuti`, `ssutí` or `ssutě`. `Clear`-loss 38 needs no
correction.
* **11c — X1 confirmed, and the 42 / 41 / 40 / 38 drift is accounted for at last.** Exactly two
gold-`Clear` rows are stored `Trash` and URL-shaped — both `http://www.arub.cz` — and D33 moves
exactly those two `Trash` → `Noisy`. **The stage printed the wrong verdict while confirming it**:
its pass condition counted every URL-shaped row (3) instead of those stored `Trash` (2). The rows it
printed were right; the summary written into it was not.
* **11b — Y4 was wrong, in our favour.** The four labels are `deu` / **`afr`** / `fin` / `eng`, so
only the German break is spared and every fix survives: **12 fixes / 1 break, errors 503 → 502,
`Clear`-loss 38 → 37 — both down.** The adoption gate passes, and the "decide the gate first"
recommendation is withdrawn. Y4's arithmetic was sound and its premise was not: a line that reads
German was detected Afrikaans.
* **And that is why it is fragile (Z5).** The fix survives only because of that mis-detection;
`Frauenzimmerbad` is exempted on a `deu` label at 0.359; `http://www.arub.cz` is detected
Cantonese. The label on a short damaged line is largely noise. **Open:** a confidence floor on
`_vowel_run_min_for()`, which would put the German sentence back at risk.
* **44.5% non-Czech is the wrong number to read; 5.8% is the right one (Z6).** The tail is
Vietnamese, Estonian, Xhosa and Uzbek — the detector failing, which `remap_lang()` absorbs. The
split acts only on `deu` + `fra`.
* `issue30_stage11_job.sh` written for the cluster in the stage 6–10 contract; not tracked, like
its predecessors. Documentation only in-tree. Suite 1,418 passing, `ruff` clean.

## 2026-09-22 (sixth entry)
- **#30** — **Documentation sync after comment 61; no code, flag or word-list entry changed.** The
tree was read against the thread's settled answers and against the collaborator documents, looking
for decisions already made that the repository did not yet say. Digest § "After the tag" (AT1–AT3).
* **AT1 — comment 61 overstated what `[allowed]` does.** It told @DanaKriv and @david-spacil that
listing a word stops the program discarding it. `shape_garbage_clauses()` never consults the list:
probed through `score_line()`, with `ssuti` listed and the witness on, `ssuti` alone stays `Clear`
but `ssuti vfetennl` is `Trash` on `ssuti`'s `initial_geminate` alone. The file header and
`tests/test_word_lists.py` both record the reach as "an open question for @DanaKriv and
@david-spacil" — it had never been asked. Corrected in `docs/issue30/README.md` and
`categorization_logic.md`; asked as Q5b.
* **AT2 — the open questions, asked.** Q1–Q3 for @DanaKriv (agree with W4; dissent on the dedup
trade; the 357 decisions), Q4–Q6 for both (what every recognised address should be under
`DOMAIN_NOTATION_CATEG`; which `[allowed]` candidates to arm and how far they reach; what
`rule_short_garbage` should answer on a short line that might be decipherable), Q7 for
@david-spacil (tag or `master` for the 508 re-check, since D40 and D44 landed after
`v1.5.1-beta`). Mirrored as plan rows H9–H13 and in `docs/issue30/README.md` § "Still open".
* **AT3 — drift fixed, each correction marked in place.** `categorization_logic.md` named a
`rule_domain_notation_clear` / `SHORT_LINE_URL_CLEAR_ENABLE` that does not exist — rewritten to the
real `rule_domain_notation_categ`, which gains gate row 0b; row 5c gains D44, its exemptions and the
gold-measured status; row 5b gains D33's URL shape; a note on what `[allowed]` does to the score.
Review request: "1950s" → "1940s" plus the Krofta clause (the sidecar agrees: 24 of 45 `Non-text`
rows in 1940s ARÚB documents), Y4's superseded prediction marked, § 3 warned that tag ≠ `master`,
new § 9. Annotation guide: the worked example row was not in the 157-row census (now `eaual to:`),
"94% `edit1` (9,649 of 10,246)" had no source (the two files give 102 of 113), one count fixed,
three § 6 questions re-framed from usefulness to legibility to match its own § 4.
`annotation_ask_README.md`: `Non-text` → leave blank, and "one notch too tight" replaced by the
split. Root `README.md`: the gold set exists and the gate result is stated; a note on
`setup/word_lists.txt` and `DOMAIN_NOTATION_CATEG`. `setup/config.txt`: the witness block's "15
lines cannot validate it" comment replaced by the measured status (comment only).
* Plan: H1–H3 / H5 carry real status, H6 names the right dropped option, H7's checklist item is
ticked, 11e's "README weight table" item was already done (`9121c4c`), two broken links fixed.
Issue log refreshed with comment 61.
* Suite unchanged — 1,422 passed, 13 skipped, 2 xfailed — and `ruff` clean.

## 2026-09-23
- **#30** — **@david-spacil answered Q7 and ran the re-check; it exposed a guard that had been gone
since 2026-09-18 (D45).** Digest § "D45", plan § "2026-09-23".
* **H5 closes.** `master`, default config (no lexicon), witness on: 326 → 335/508; 16 lines moved,
11 fixed / 2 broken / 3 wrong either way. Tag and `master` differ on `Frauenzimmerbad` only.
* **D45 — `cc4990e` deleted both round-2 witness guards.** `_RE_FUSED_GRID_REF` (`S-VIIIb`) and
`has_expected_lang_diacs()` were added in `9bc218b` and measured in round 2 (14/1, p = 0.00098),
then deleted that evening by a lexicon-parsing commit; `031fa58` restored the pre-round-2 config
block the same hour. A stale working copy, not a decision, and no test held either guard. Every run
from 5f on scored the guard-less witness; S4's 05a-vs-05f comparison crossed the deletion and is
marked confounded.
* **Grid guard restored** in `shape_garbage_clauses()`'s line-level veto (witness-local, inert while
the flag is off), with its history in the comment, and **pinned**: the seven-string series and a
narrowness test in `tests/test_shape_witness_vocabulary.py`, plus an `S-VIIIb` row in the wiring
test's keep list. Checked both ways — 9 failures with the guard removed, all green with it.
Expected on his run: 336/508, `Lokolieace: •VIII,` the only break (Q6's case).
* **Not restored, open for the maintainer:** the German-diacritic veto (overlaps D44, moves ~239
corpus lines, needs its cache registered and its own A/B). **Flagged:** the config lexicon block
`031fa58` put back is wrong in both its versions since W2.
* Docs: review request § 3 (✅ block with his table, the `S-VIIIb` sentence corrected, Q7 closed in
§ 9 and the banner), `docs/issue30/README.md` "Still open", `categorization_logic.md` row 5c.
Issue log refreshed with his comment.
* Suite on `origin/test` `4ed309a`: 1,441 → **1,449 passed** (the 8 new tests), 13 skipped, 2 xfailed;
`ruff` clean; `recategorize_from_csv --report-only` over `data_samples/DOC_LINE_CATEG` changes 0
categories — the flag is off, so nothing moves.

## 2026-09-23 (second entry)
- **#30** — **@david-spacil confirmed the repair: 336/508 on `3b02959`** (11:05 UTC). `S-VIIIb` is
`Clear` again and `Lokolieace: •VIII,` is the only break (15 moved: 11 fixed, 1 broken, 3 wrong
either way); with the flag off, 0/508 change against `4ed309a`, so the restored guard is inert until
the flag flips. H5 and Q7 are closed for good. He is taking Q1–Q6 through with @DanaKriv by e-mail.
* **Then a sync of the tree to the settled answers — text, plus one report fix; no behaviour
change.** No flag, threshold, `[allowed]` entry or config value moved: every `KEY = value` line of
`setup/config.txt` and every entry of `setup/word_lists.txt` is byte-identical, and
`recategorize_from_csv --report-only` over `data_samples/DOC_LINE_CATEG` still moves 0 categories.
* **The coupling advisory, re-stated.** `uncoupled_witness_warning()` (docstring and stderr text) and
the `setup/config.txt` witness block keep the rule — never arm the witness without a table, advisory
only — but its reason is now corpus exposure: 37,555 kept lines at risk with no table against 6,714
with the 113,100-document one (08f → 9b; 9b also carries D33), and what the table spares is led by
`ppole`, `ARCHAIA` and the Latin binomials. The retracted 1:3 / 1.7:1 figures (scored against
`categ`, 90.5% of the gap `ppole`) survive as one marked history line.
* **Config comments** brought up to 08d (vocabulary signal: reject), 08e (glyph stripping: null), 10d
(global vowel run 4: rejected), 05e (`MIN_DF` stays 3) and 5c (convict clause: rejected), with the
gold runs noted as predating the grid-guard restore and `[allowed]` noted as commented out and not
reaching the shape tests (Q5b).
* **Parity fix — the one code change.** `tools/short_garbage_witness_report.py` now passes each row's
raw `original_lang` to the witness, as `classify_TEXT.score_line` has since D44 (`"?"` → the strict
threshold, production's default), and its banner prints `VOWEL_RUN_EXEMPT_LANGS=` /
`VOWEL_RUN_MIN_EXEMPT=` plus a no-language note for `--lines`. Before, every row got the Czech
threshold, so German rows the gate spares (`Dauerleihe`) counted as exposure. New tests: a CSV
judged per row language, the banner guard now also scanning `_vowel_run_min_for()`, and the
`--lines` note — all fail on the old tool.
* **`ppole` is an abbreviation everywhere now** — the per-collection note `build_token_lexicon.py`
writes into every table header, its docstring and CLI note, `ocr_neighbours.py`'s CLI note (which
contradicted its own docstring), and `tests/test_ocr_neighbours.py` (a test renamed, no assertion
weakened). Dangling `30.runbook.md` pointers repointed in code, config and `tools/gold/GOLD.md`.
* **Docs.** `issue30_gold_ab_findings.md`: a D45 top section and 🛑 markers where D45, W2, D33 and
11a/11b overturned it, and its § 3 blockquote no longer swallows the paragraph it corrects. Review
request: the `3b02959` row, "should read" → confirmed, the question counts fixed, § 10 (Q8).
`docs/issue30/README.md`: Q7 at 336, a Q8 row. `RULE_COVERAGE.md` / `SWEEP_NOTES.md`: the INERT
class. `service/README.md`: the `Clear` threshold is 0.80, not 0.85. Root `README.md`: the #30
limitation dates from `v1.5.0-beta` (PR #48 merged 15:37 UTC, after `v1.4.7-beta` at 09:34).
`CONTRIBUTING.md`: an `unreleased` row for the post-tag work.
* **New, optional question — Q8 (plan H14):** are `ä`/`ö`/`ü`/`ß` reliable signs of German in this
archive, or does damaged Czech produce them? It decides whether the German-diacritic veto D45 left
out (~239 witnessed lines on the gold corpus, 156 kept today) is worth its own measurement.
* Suite 1,449 → **1,452 passed**, 13 skipped, 2 xfailed; `ruff check` and `ruff format --check`
clean; `check_version` agrees. Committed locally, not pushed.

## 2026-09-23 (third entry)
- **#31** — **`--method text-lines`: any text-bearing input → ordered pages × lines → CSV rows.**
K4TEL re-scoped the issue:
  * DOCX and PDF must be accepted as ordered pages;
  * every sequentially readable textual format should be;
  * lines become CSV rows;
  * pages and lines encode reading order and blocks for non-paged formats;
  * input handling must be strict;
  * readers should be lightweight;
  * ALTO is untouched and categorization is not run.
  Delivered as full files in chat for review — **not committed or pushed**. Plan § "Phase 3"
  (D9–D20); digest refreshed.
* **Status reconciled first.** `31.plan.md`/`31.digest.md` had said "design only" since 07-25 while
  the JSON design (D1–D8) was on `test`; #37 had since added `--force-single-page` and the E2E suite.
* **Sibling survey.** nlp-enrich has no PDF/DOCX reader (its flexiconv→TEITOK adapter is
  non-functional, nlp-enrich #10). llm-enrich's `digital_to_json.py` (pdfplumber + python-docx) is
  `digital-convert`'s: extension-only, no corrupt/encrypted handling, DOCX as one page. Reused: its
  PDF text-layer thresholds, its deterministic fixture builders, and its no-AGPL licence policy.
* **New:**
  * `text_formats.py`: content-first detection; stdlib + lxml readers for DOCX, XLSX, PPTX,
    ODT/ODS/ODP, EPUB, RTF, HTML/hOCR, PAGE XML, TEI, XML, JSON/JSONL, CSV/TSV, Markdown and TXT;
    pypdfium2 for PDF (a per-page text-layer class: none/garbled/ocr/digital);
    charset-normalizer restricted to cp1250/iso8859-2/cp1252.
  * the stage scripts `text_split.py` (pages + `ingest_report.csv`/`pages_report.csv`),
    `text_stats_create.py` (hyphen-safe ids) and `extract_TEXT_2_TXT.py` (classify-ready text +
    `DOC_LINES_TEXT/<doc>.csv` line tables whose numbering equals `DOC_LINE_CATEG`'s).
* **Robustness:** a reason code per file; zip-bomb caps checked on declared sizes; no-entity XML
  parsing; PDFs in a subprocess with a timeout; atomic page directories; doc_id collision and
  invalid-id refusal; symlink/FIFO/lock-file skipping; `--strict`.
* **Contract.** `source.origin` is truthful per class (`ocr:*` / `digital-born-<kind>`). New guard
  in `document_hook`: §1a only warns when not strict, so without it classify/aggregate would have
  written OCR categories into digital-convert's records. Positional blocks are held back for them,
  unless a page carries the `needs_ocr` hand-off.
* **Other code changes:**
  * `classify_TEXT.load_page_index` keeps `0001`/`NA` doc ids;
  * `run_pipeline` is table-driven per format, with a warning when `--input-csv` does not reach
    extract/classify (a trap that predates this work);
  * `/process` accepts all of the above as `task_type=document`;
  * `release.yml` bundles `text_formats.py` + `page_split.py`;
  * config `[TEXT_INGEST]`, two conditional `para_config` components, requirements.
* **Samples and docs:** `data_samples/TEXT/` (CTX000000004–14) and `data_samples/JSON/CTX000000015.json`
  (closes the "no JSON sample" gap). New `docs/text_inputs.md`; README Steps 1–3, API and paradata
  sections (plus three stale spots fixed); `service/README.md`; `CONTRIBUTING.md`.
* **Unchanged, verified:** `page_split.py`, the ALTO/JSON stats scripts and extractors,
  `aggregate_STAT.py` and every hub-canonical file. `run_pipeline --dry-run` for all four ALTO/JSON
  methods is byte-identical before and after.
* **Suite 1448 → 1581 passed**, 11 skipped, 2 xfailed, 0 failed. `ruff check` and
  `ruff format --check` are clean; coverage is 72.7%. `tests/test_alto_tools.py` now selects ALTO
  samples by root element (the same 10 files), so the new PAGE XML sample is not treated as ALTO.
* **Cross-repo follow-ups:**
  * hub `KNOWN_PIPELINE_SUFFIXES` (office/PDF suffixes);
  * hub `test_document_required.py` (a fifth extractor twin);
  * hub docs that call alto's input ALTO-only;
  * llm-enrich V-1;
  * the stale llm-enrich "program name" TODO.

## 2026-09-24

* **#31 on `test`.** `103e30a` "edits issue #31 - non-alto input formats added" landed the `--method text-lines` work
  delivered on 09-23 (the "not committed or pushed" note above is historical). Not in a release yet.
* **TEITOK round 4 (atrium-nlp-enrich umbrella plan, Stage 7) — audit, dev logs.** Checked this repo's TEI/TEITOK
  reader against nlp-enrich's TEITOK format 2 (v0.21.0): `read_tei` renumbers pages (ignores `<pb n>`, drops empty
  pages), ends a line at every `</s>`, and has no `</n>` repair or TEITOK fixture. nlp-enrich now depends on this repo's
  `page_num` (its UDPipe chunks were being counted as pages), and with `FLEXICONV_ANNOTATE` a `DOC_LINE_CATEG` table
  wins at its stage 1 while the layout comes from flexiconv. Seven code comments cite `atrium-project#13` where they
  mean atrium-llm-enrich #13. #31 digest + plan refreshed ("not on test" and "nlp-enrich flexiconv path
  non-functional" corrected; a TEITOK handoff section and follow-ups added).
* **#31** — K4TEL posted the `text-lines` status on the issue (06:48).
* **TEITOK follow-ups — implemented the same day (delivered as files, not yet on `test`).** `read_tei` keeps every
  `<pb/>` as a page (blank ones too) labelled with `pb@n`, and in tokenized TEITOK takes lines from `<lb/>` rather
  than `</s>`; `parse_xml_bytes` repairs the legacy `</n>` exactly (`name_close_repaired`); three new tests;
  `docs/text_inputs.md`; the seven `atrium-project#13` comments now say `atrium-llm-enrich#13`. Suite **1588 passed**
  (1585 before), 0 failed; `ruff` clean. *(Superseded: on `test` since `fb72526`.)*

## 2026-09-24 (second entry)
- **#31 Phase 4 — hardening and more dialects** (plan § "Phase 4", D21–D35; digest refreshed). K4TEL asked for the
  subtask to be re-inspected against every issue's dev logs and the sibling repos, and for its gaps in docs, code and
  config to be closed:
  * handling of users' inputs strict enough;
  * every sequentially readable textual format accepted;
  * ordered lines as CSV rows;
  * the ALTO workflow unchanged;
  * categorization never run.

  Audited at `fb72526` with all four repos fetched at their `test` HEADs. Delivered as full files in chat; the
  code, tests, config and samples landed on `test` as `267e334` (unreleased).
* **K4TEL's decisions:**
  * a per-kind origin override, `[DOCUMENT].SOURCE_ORIGIN_BY_KIND`;
  * the doc-id fix in classify/aggregate, ALTO-neutral and never run;
  * DOCX/ODT notes on their page, `[TEXT_INGEST].NOTES = page|end|skip`;
  * all four new input groups (OCR exports, ZIP bundles, compression wrappers, subtitles + e-mail).
* **New kinds:**
  * `tesseract-tsv`, `abbyy-xml` and `djvu-xml`, with native pages and `ocr:*` origins. Word and character rows are
    joined into lines; they used to come out as one word or one character per line.
  * `srt`, `vtt`, `eml` and `mbox`: a page per message, Subject then text/plain.
  * gzip/bzip2/xz wrappers, under the existing size and ratio caps.
  * `zip-bundle`: a ZIP of per-page OCR files read as one document, in natural order. Metadata and images are
    ignored, one kind is kept per stem, and PDFs and nested containers are skipped.
  * Sniffing is rewritten over bytes. `%PDF-` must lead the file, so a ZIP storing a PDF is no longer "pdf". A new
    reason code `unreadable`.
* **Reader fixes:**
  * PAGE-XML table cells and nested regions;
  * CSV/TSV stray-quote re-parse (`csv_unbalanced_quote`), and a numeric column is never the text;
  * JSON line granularity (Azure Read v3 and Textract no longer duplicate each line); JSON no longer imports pandas;
  * sheets over `MAX_LINES_PER_PAGE` continue on further pages;
  * ODS comments and numbers dropped, hidden sheets and slides counted;
  * RTF per-font code pages and surrogate pairs;
  * lone surrogates dropped (they crashed the page write);
  * TEI P4, corpora and `<choice>`;
  * EPUB `%`-hrefs;
  * lxml elements tracked by identity, not `id()`: a real flake that could skip a PAGE-XML line.
* **Strictness:**
  * ingest status `partial` (read with a lossy note), which `--strict` counts;
  * page directories: only a directory of nothing but `<doc>-<n>.txt` is ever replaced, and the previous pages of a
    failing document are removed (`stale_pages_removed`). This closes the `rmtree` hazard of output dir `.` with an
    input `setup.txt`;
  * per-document isolation in the extract and stats stages;
  * `--strict/--no-strict` on both stages and through `run_pipeline`;
  * `STRICT` validated.
* **Other code:**
  * `document_hook`: the `SOURCE_ORIGIN_BY_KIND` parser and resolver, `DIGITAL_CONVERT_KINDS`, and a docstring
    rewrite (stale program names, dead link).
  * `run_pipeline`: `[PIPELINE].INPUT_DIR_TEXT` (a bare `--method text-lines` used to ingest the ALTO samples);
    `--input-csv`, `--strict` and `--source-origin` pass-through.
  * classify/aggregate read `file` as text, and aggregate sorts naturally. `0001` stayed `1` before, and mixed ids
    crashed the sort.
  * The service honours `[TEXT_INGEST]` and the origin keys and decodes `.txt` like the batch path. Unsupported →
    400, everything else → 422, including a new `no_text`.
  * Both frontends' `accept=` lists are pinned to `supported_extensions()`.
  * Report-only page flags: `mojibake_cp1252` (llm-enrich's CP1250↔CP1252 table, made conservative), and
    `mirrored_text` / `rotated_text` from PDF matrices.
* **Config, samples, docs:**
  * `setup/config.txt` (`SOURCE_ORIGIN_BY_KIND`, `NOTES`, `INPUT_DIR_TEXT`), `.gitignore`, `.env.example`;
  * `data_samples/TEXT/CTX000000016–24`: Tesseract, ABBYY, DjVu, SRT, VTT, EML, MBOX, `.txt.gz` and a bundle;
  * `docs/text_inputs.md` rewritten (detection order, matrix, bundles, notes, blank pages, page ids, reports and
    statuses, reason codes with HTTP statuses, flags, the origin override);
  * `README.md`, `CONTRIBUTING.md`, `service/README.md`, `data_samples/README.md`;
  * plan header repaired; digest title typo "othet" fixed.
* **Unchanged, verified:**
  * the ALTO/JSON scripts (`page_split.py`, both stats scripts, the three ALTO extractors, `extract_JSON_2_TXT.py`)
    and every hub-canonical file;
  * `run_pipeline --dry-run` byte-identical to `fb72526` for eight ALTO/JSON variants;
  * classify's re-read and aggregate's sort replayed byte-identical on `data_samples/DOC_LINE_CATEG(_gpt)`;
  * strict E2E on the 20 text samples: all `ok`, 94/94 line-table rows match, every `doc.json` validates;
  * a hostile-input directory gave a reason for every file and wrote nothing outside `out/`.
* **`267e334` turned Paradata Canonical Drift red.** The hub-canonical `tests/test_env_contract.py` held the contents
  of `tests/env_contract_data.py` (a file mapped to the wrong path on apply), and the data file kept its old text.
  Both were re-sent: the test byte-identical to hub `v1` (`eec0682`), the data file in its Phase 4 version. A local
  replay of the drift loop passes all 17 manifest files. The same follow-up carries the docs and dev logs and an Apple
  `.pages` fix: a package with a preview image is `archive_unsupported`, not `image_needs_ocr`.
* **Suite 1584 → 1707 passed**, 11 skipped, 2 xfailed, 0 failed (baseline at `fb72526` in the same environment).
  `ruff check` and `ruff format --check` are clean. Categorization was not run: torch and fasttext are not installed.
* **Cross-repo follow-ups:**
  * hub `KNOWN_PIPELINE_SUFFIXES` (office/PDF/new suffixes; `.md` is already there);
  * hub `test_document_required.py` (the text writers; drifted line references);
  * ALTO-only hub docs;
  * the hub `ORIGIN_ORIGINATORS` `digital-born` prefix, which covers kinds digital-convert cannot read;
  * llm-enrich V-1.
* _Status 2026-09-24 (round 5):_ the ALTO-only hub docs are fixed (see the next entry).

## 2026-09-24 (third entry): pushed; #30 answers; round 5 — input formats reference

* **Pushed and green.** Phase 4 landed as `267e334`, then `3bd10f9` (the env-contract test restored — Paradata
Canonical Drift green again) and `2e2794d` (docs); `test` = `master` = `2e2794d`, CI green on both. Unreleased.
* **#30** — two answers arrived on 2026-09-23 after the last revision: @david-spacil's Q8 (5795411354: ~73 % of short
umlaut lines are German, ~13 % misread Czech, ~10 % rubbish — a German-letter exemption would keep a mild existing
error, so the left-out veto is worth measuring) and @DanaKriv's Q3 (5798302434: the 357 decisions by the end of next
week, ≈ 2026-10-02). Recorded in the #30 digest and plan; nothing switched on.
* **Round 5 (docs only in this repo).**
  * `docs/text_inputs.md` opens with **Formats and their standards**: for every adopted input (ALTO, PAGE XML, hOCR,
    ABBYY FineReader XML, DjVuXML, Tesseract TSV, OCR JSON, PDF text layers, TEI/TEITOK; office, EPUB, RTF, HTML,
    Markdown, CSV, JSON, text, subtitles, e-mail, bundles) the standard and its steward, typical producers, what the
    format records (pages, lines, coordinates, confidences, typography), what this repo keeps and the `source.origin`;
    and where the coordinates go (atrium-nlp-enrich's TEITOK takes boxes from ALTO or flexiconv conversions only).
  * **Found:** `page_split.py` splits ALTO in the **v3 namespace only** — a v2/v4 file gets `No <Page> elements found`
    and no pages (verified on synthetic v2/v3/v4 files). Documented in §8 and a README note; the fix (derive the
    namespace from the root, as `service/utils.py` does) is proposed, not made.
  * §2 *Page ids* now says that nlp-enrich numbers TEITOK pages by their order in the ALTO file, not by
    `PHYSICAL_IMG_NR`, and that `DOC_LINE_CATEG` has no `page_label`.
  * README: intro sentence on the other inputs, the Step 1 pointer, the ALTO v3 note, one broken anchor
    (`#-paradata-logging`) fixed; CONTRIBUTING's unreleased row notes the docs.
  * Dev logs: #2/#3/#4 (milestones; the rules and docs moved on with #30), #30 (answers), #31 (merge state, round 5),
    **#37 ready to close** (llm-enrich's `json_to_md.py` reads a json-keys record without an adapter, checked).

## 2026-09-25: #31 Phase 5 — the remaining gaps, and a first run on real engine output

* **Asked:** cover all remaining gaps of #31; deliverables are full files in chat (no patch files, no remote actions),
  so nothing below is pushed. Decisions with K4TEL: this repo + hub + llm-enrich (page-classification joined for two
  tests), json-keys fixed by default, `ORIGIN_ORIGINATORS` kept, only our own Tesseract output committed, and the hub
  suffix list extended although `CTX01.scan.pdf` becomes `CTX01.scan`.
* **ALTO/JSON traps closed (D36–D44):** `page_split.py` splits every ALTO version and skips non-ALTO roots by name,
  and a re-split removes stale page files; hyphenated doc ids survive the stats stage; json-keys reads only the split
  page, each text once (`page_text_lines`, also the service's JSON path); **found** — the stats rows followed the
  directory listing, so `content.text` could start with page 2 — rows are in page order now; `0001` ids reach every
  extractor; `--input-csv` reaches extract and classify, and text-lines has `[EXTRACT].INPUT_CSV_TEXT`; resume only
  while the output is newer than its input (classify re-classifies a changed document, lists foreign outputs), and
  split/extract rewrite a page file only when it changed, so an unchanged full re-run still skips; the
  dry-run tags page_split `[paradata]`; the dead commented-out `split_json_document` is gone.
* **Real engine output (D45–D47):** Tesseract 5.3.4 installed in-session; two rendered Czech pages → TSV/hOCR/ALTO read
  exactly; **found** — PDFium's line-end hyphen marker (`\x02`, U+FFFE) was stripped and merged two lines; restored;
  **found** — a Tesseract ALTO was `ABBYY-ALTO`: text-lines now records the engine an ALTO/hOCR file names. New
  samples `CTX000000025.tsv`/`CTX000000026.hocr` + `tools/make_tesseract_samples.py`. Four AWS Textract responses and
  Azure's example result (in-session only): both JSON methods give exactly the engine's LINEs; json-keys used to write
  3–6× as many.
* **Cross-repo (D48–D49), as files:** hub `KNOWN_PIPELINE_SUFFIXES` (+ skeleton mirror, tests), `test_document_required.py`
  (function anchors, the text-lines writers), V-1 docs, the origin decision; llm-enrich V-1 (`DROP_CATEGORIES` =
  `UNTRUSTWORTHY_LINE_CATEGORIES` — the hub had called it done on 09-16, the code had not changed); page-classification's
  two doc-id tests.
* **Verified:** suite 1707 → 1750 passed, 0 failed; `ruff` clean; coverage 75.4 %; dry-run diffs only as intended; v3
  ALTO/JSON splits byte-identical; strict text-lines E2E 22/22 `ok`, 128/128 line-table rows, 22 valid records; json-keys
  and alto-tools E2E (v2, v4, `0001`, hyphenated, Tesseract ALTO) correct and in page order; the new hub files swapped
  into all five tool repos move only page-classification's two tests. Categorization not run.
* **Still open:** the re-vendor sequence (hub merge → retag `v1` → three files into five repos, page-classification's
  tests with them); nlp-enrich's TEITOK page numbering (Pitfall 14, certain for Tesseract ALTO); ABBYY/DjVu XML
  synthetic-only; a classify output left by a crash counts as current.

## 2026-09-25 (later): what llm-enrich's converter does now — docs corrected (llm-enrich #18)

* llm-enrich #18 is on its `test` @ `c3575f5`. Three statements here about its `digital_to_json` stopped being true:
  that it reads a DOCX as one page (`docs/text_inputs.md` §6, `text_split.py`), has no column detection (§5), and
  dispatches by extension (`document_hook.py`). Now it counts DOCX pages with this repo's `auto` rules, detects PDF
  columns, sniffs content and applies this repo's mojibake guard (the same thresholds). Text corrected; **no code
  change**. `page_count` stays unwritten for a DOCX: the two tools' `PAGE_BREAKS` settings are separate, and
  `set_source()` keeps the first writer's value, so the count is left to the plane's originator.
  `DIGITAL_CONVERT_KINDS` is unchanged.
* Re-vendored with the hub's #18 follow-ups: `atrium_document.schema.json` (`lines[].style.region` declared, a closed
  enum no code here writes), `para_licenses.py` (CDLA-Permissive-2.0 ranked 1), `tests/test_para_licenses.py`.
* `digests/31.digest.md` gains a dated correction.
* Verified: `ruff` clean; `tests/test_para_licenses.py`, `tests/test_document_originators.py`,
  `tests/test_text_split.py`, `tests/test_document_hook.py` and `tests/test_text_formats.py`: 324 passed, 0 failed.
  **Not pushed: files delivered in chat.**

## 2026-09-26: AMČR baseline (atrium-project#67) — every digest+plan pair refreshed

* **What arrived:** [atrium-project#67](https://github.com/ufal/atrium-project/issues/67) (motyc, AMČR): close #31
  (*"released in 1.6.0-beta"*); finish #2, #3, #4 and #30, *time-boxed*; defer #23. No AMČR comment on this repo's
  threads — the ruling is in #67 only. **Adopted by ÚFAL as binding.**
* **Also 2026-09-26:** `atrium_document.schema.doc-schema-v1.json` added (`6e865a2`); `tests/test_schema_freeze.py`
  re-vendored as blob `7c35fbf1` (`b0b93b8`), which turned para-drift green again after the hub's re-wrap.
* **Dev logs:**
  * `31.*` 🔒 **close-out** — released in v1.6.0-beta; K4TEL's 09-25 11:45 and 13:32 comments added. Phase 4's
    either/or is decided: **extend digital-convert** (llm-enrich#10 §12 W2). What continues here for the pilot is
    listed in the plan's close-out section: the page-subset merge of AMČR's OCR ALTO (W4), scoring born-digital lines
    (W3), `--record-only` for the bulk PSNC ALTO import (#67 R3), the seed read-back fix, `CreateAction` in the
    response, the `[TEXT_INGEST]` caps as environment settings (hub #53).
  * `2.*`, `3.*`, `4.*`, `30.*` ✅ **finish, time-boxed** — proposed box **2026-10-16**, to confirm on 30 Sept. #2 closes
    on `docs/categorization_logic.md` (two invariants, two opening prompts), no longer on the deferred gold set; #3's
    review round moved to #30, its three edge cases go to #30's annotation round or after the pilot; #4's source of
    truth corrected to `docs/categorization_logic.md`; #30's open list split into *inside the box* (@DanaKriv's
    decisions, Q1/Q2/Q4–Q6 answered or defaulted, one release) and *after the pilot* (German veto, Z5, re-grade,
    rotation re-measure, stages 9a/9c/9e).
  * `23.*` ⏸️ **defer** — with the gold-set training (#5/B1).
* **Found (hub #67 plan §B):** `service/text_api.py:502` names the saved seed after the filename-derived id and reads
  it back at `:527-528`, while `finalize()` writes under the seed's id — `/process` returns an AMČR seed without
  alto's blocks when the two ids differ. Same shape in `run_pipeline.py:346-377`. Read, not reproduced.
* **Pair to remove** (issue closed 2026-09-25): `37.*`.

  **Not pushed: files delivered in chat.**

## 2026-09-30 (after the meeting): the rename to ocr-postprocess (#56)

* **What arrived:** the meeting with AMČR renamed the tool (the report's §2.2 row now reads `ocr-postprocess`), and
  K4TEL opened #56 at 15:13: rename to `ufal/atrium-ocr-postprocess`, keep the pipeline.
* **Dev logs:**
  * `56.*` 🆕 — three layers of name: the repository (redirects git and web, not Pages or GHCR), the service identity
    (the hub's release gate fails a changed `x-atrium-service` whatever the version — a declared-rename rule first),
    the program id (a successor beside `alto-postprocess` in the shared contract, one schema round with hub #71/#73).
    After the 16 October time-box release; first release under the new name 2.0.0-beta; script names kept; this
    repository owns the readers the born-digital converter vendors (llm-enrich#28 §B).
  * `2.*`, `3.*`, `4.*`, `30.*`, `23.*` 🧭 post-meeting banners: the rename comes after the box; per issue, what it
    touches (the line-category table, born-digital scoring after W3, the docs around `categorization_logic.md`, the
    re-scoring pass under the successor map, #23 resuming in the renamed repository).
* **Found:** the program name is written in six places here (`document_hook.py:43`, `extract_ALTO_2_TXT.py:167`,
  `extract_JSON_2_TXT.py:226`, `extract_LytRdr_ALTO_2_TXT.py:415`, `extract_LLM_ALTO_2_TXT.py:211`,
  `text_stats_create.py:163`) and read at `text_util.py:91`; ~1 060 mentions of `alto-postprocess` across the six
  repositories.

  **Not pushed: files delivered in chat.**

## 2026-09-30 — atrium-project#72 round 1: `/process` logs its PDF and encoding readers; the production image declared
* `service/text_inference.reader_components()` names the components the document reader used (`pypdfium2` for a PDF,
  `charset_normalizer` when the encoding was detected); `process_document`/`process_text_file` collect them and
  `service/text_api.py` logs each with `para_logger.log_component`, as the CLI (`text_split.py`) already did
  (atrium-project#6, the 09-26 promise). Tests in `tests/test_text_inference.py` and `tests/test_api_contract.py`.
* `.github/production-image.json` (the `api` target: `service/text_api.py` and what it reaches), checked by the hub's
  `tools/ci/image_closure.py`; `docker.yml` names `api` as the production target. Revendored the three
  declared-rename files — the rule #56 needs (`attach_openapi_contract(..., previous="alto-postprocess")` at the rename).
* Tag draft: `v1.7.0-beta`. **Not pushed: files delivered in chat.**

## 2026-10-01 — #30 (now atrium-ocr-postprocess#3): @DanaKriv's 357 decisions returned

* **What arrived:** @david-spacil's 2026-10-01 09:52 comment — Q1 ✅, Q2 ✅, Q4 `Clear`, Q5 a PR to follow, Q6
  "wait for the annotation, else `Trash`" — and `anotace_Dana.zip`: the ask's `census.csv` / `sample.csv` /
  `frame.json` with `gold_categ` filled (249 of 357; every blank a non-Czech line). They replace the blank
  ask in place in `docs/issue30/` (line endings normalised to LF; the diff is the labels only).
* **Found:** D46 — the shape witness read comma- and slash-joined words as one token; both of Dana's at-risk `Clear`
  labels and 41 readable German blanks fired only because of it. Fixed witness-locally; the lexicon builder and
  `ocr_neighbours` follow, so the cluster table must be rebuilt.
* **Decided by measurement:** Q6 stays `Trash` — a companion-word grade helps the census head (358 → 275) and hurts
  the tail (1,180 → 1,636).
* **Code:** `text_util.py` (D46), `setup/config.txt` (Q4 `Clear`), `tools/project_annotation.py` (new: `report`,
  `join`), `tools/short_garbage_witness_report.py` (`--from-distinct` repeatable, family-aware),
  `tools/build_token_lexicon.py`, `tools/ocr_neighbours.py`; tests: `test_witness_fused_tokens.py`,
  `test_project_annotation.py`, domain-notation / rule-coverage / pipeline-parity / witness-report / vocabulary
  updates, golden +1 edge case. Suite 1,893 passed / 13 skipped / 2 xfailed; `ruff` clean; `data_samples` re-score
  moves 0.
* **Dev logs:** `30.*` 📬 new top sections (digest R0–R5; plan box status, D46, stage 12 and its flip rule; H1–H3,
  H9–H11, H13 status cells). `docs/issue30/README.md`, `annotation_ask_README.md`, `docs/categorization_logic.md`,
  `tools/gold/GOLD.md` in step.
* **Cluster:** `issue30_stage12_job.sh` (12a lexicon → 12b join → 12c stage → 12d preflight → 12e projection →
  **12f flag A/B on Dana's lines** → 12g gold gate post-D46 → 12h exposure).

  **Not pushed: files delivered in chat.**

## 2026-10-01 (later) — #30: `test` synced, Q5b answered and implemented

* **Synced:** `origin/test` (`ac87fb2`, `d3e0a52`) carries the delivered #3 set; merged into the working branch with
  `test`'s copies (table re-padding, `.gitignore` venv rename). Tree identical to `test` before the change below.
* **What arrived:** Q5b — "yes, listed means never evidence of damage"; @david-spacil prepares the Q5a PR.
* **Code:** `shape_garbage_clauses()` skips `[allowed]` tokens in every clause (`text_util.py`); `_is_allowed_token`
  docstring, `setup/word_lists.txt` header and `setup/config.txt` comment say so; three tests in
  `tests/test_word_lists.py`. Inert while `[allowed]` ships empty.
* **Docs:** `docs/categorization_logic.md`, `docs/issue30/README.md`, digest R4, plan H12 + box table.
* **Cluster:** `issue30_stage12_job.sh` pre-flight prints the active `[allowed]` entries, so a run made after the Q5a
  PR says so in its own log.

  **Not pushed: files delivered in chat.**

## 2026-10-01 (evening) — #30: Q5a landed (PR #7), 19 tests re-pointed

* **What arrived:** @david-spacil's PR #7 (`115e632`, merged on `test` as `411de7f`) switched on 34 reviewed `[allowed]`
  entries; with Q5b live, they are never evidence of damage to the witness.
* **Broke:** 19 tests — 12 in the lexicon / language-split / witness-report suites that used the listed words as
  shape-only examples, 7 in `tests/test_word_lists.py` that pinned an empty list.
* **Fixed:** `without_allowed_words` fixture in `tests/conftest.py` (the shipped file with only the `[allowed]`
  entries removed) for the mechanism tests; `REVIEWED_ALLOWED` pins the shipped set; new
  `test_the_shipped_list_reaches_the_witness`. Stale "ships empty" wording fixed in `text_util.py`,
  `setup/config.txt`, `setup/word_lists.txt`, `README.md` (also its stale `DOMAIN_NOTATION_CATEG` line),
  `docs/categorization_logic.md`, `docs/issue30/README.md`.

  **Not pushed: files delivered in chat.**

## 2026-10-01 (night) — #30 (now atrium-ocr-postprocess#3): stage 12 read; flag held; D47 + stage 13 defined

* **What arrived:** stage 12's `logs12.log`, `12b_docs.txt`, `12b_dana_sidecar.csv`, `12e_projection.json`,
  `12f_discordant.csv`, `12g_discordant.csv`, `12h_witness_distinct.csv`.
* **Found:** the gold gate passes (12g: errors 510 → 499, `Clear`-loss 38 = 38, p = 0.0034); on @DanaKriv's 826 lines
  the flag is harmless and nearly idle (12f: 648 → 642, `Clear`-loss 1 = 1, p = 0.24; 3 direct fixes, 9 via the
  cascade, 6 breaks all `PocEaovy soubor` in one document). The text-only projection does not hold: gate 6 consults
  the witness on ~3% of the lines it would convict (AA4). The current tree is 133 errors worse than the July batch on
  her lines, 588 of 826 at `Clear` where gold has 4 (AA5).
* **Decided:** flag HELD (K4TEL) though the flip rule is met; D47 — a witness floor, a convicted short line is never
  `Clear` — proposed behind `SHORT_GARBAGE_WITNESS_FLOOR` (boolean, ships false); stage 13 defined, its job written.
* **Dev logs:** `30.digest.md` § "Stage 12 read against its own delivery" (AA1–AA8) and a 🛑 on R1; `30.plan.md` top
  block (flip-rule outcome, D47, stage 13 and its decision rule), checklist.
* **Corrected in place:** `docs/issue30/README.md`, `docs/categorization_logic.md` (row 5c), `setup/config.txt`,
  `text_util.py` (comment) — the projection no longer reads as an effect.
* **Cluster:** `issue30_stage13_job.sh` — 13a runs now; 13b–13e and opt-in 13r run once D47 is in the tree.

  **Not pushed: files delivered in chat.**

## 2026-10-04 — `POST /score_record`: W3, the quality model scores a born-digital record (atrium-digital-convert#4, #2)
* **Why:** W3 on atrium-digital-convert#4 (agreed with AMČR): born-digital lines get the same quality answer as
  OCR lines, via "one additive rule in the shared module". `/process` writes nothing into a `digital-born-*` record
  (§1a), so W3 had no path.
* **Code:**
  * `POST /score_record` (`service/text_api.py`). `document_json` is required; `pages` (record page keys) optional.
  * Lines are scored exactly as they are (`text_manager.classify_line_texts` → `_classify_lines`), and every answer
    maps back onto its row.
  * `Garbage`/`Inverted` lines (digital-convert's decode verdict) and lines without text are skipped and counted.
  * `MAX_PAGES` and `MAX_LINES_PER_PAGE` bound the work (413).
* **Write path:** `document_hook.write_scores()` writes the scoring fields only. Any other field is refused
  (ValueError); it updates existing rows only and never writes `source`. On a born-digital record that is the hub's
  new `SCORING_FIELDS` co-contribution: the stamp reads `contribution: "scoring"`.
* **Other changes:**
  * `DIGITAL_CONVERT_KINDS` gains ODT, ODS, XLSX and RTF (digital-convert `v1.1.0-beta` reads them with this repo's
    `text_formats.py`); `test_text_split` moves its note case to PPTX.
  * Re-vendored `atrium_document.py` / `tests/test_document_originators.py`.
* **Tests:** `tests/test_score_record.py` (17, patched classifier, response checked against the published spec).
  Full suite 2005 passed. The real app (stand-in scorer) ran live against digital-convert's `/describe`.
* **Docs:** `service/README.md` (§ Scoring a record), README and `docs/text_inputs.md` (the kinds digital-convert
  reads), CONTRIBUTING row. The spec stays compatible (additive).
* Tag draft: `v1.9.0-beta`. Pushed as `648aae7`.
* 2026-10-04, evening: the CONTRIBUTING row now also names the #3 changes this release carries (the witness-floor
  rule, shipped off; `tools/ab_constant_eval.py`'s Clear-demoted count; `setup_api_server.sh`'s `venv-ocr`).

## 2026-10-05 — W4: the OCR hand-off merges an ATR ALTO page into the born-digital record (atrium-digital-convert#4)
* **Why:** AMČR's requirement on atrium-digital-convert#4 (26 September) and #2: the pipeline OCRs the pages
  digital-convert flags `needs_ocr`, and "ocr-postprocess merges those pages into a record that digital-convert
  started, keeping its born-digital pages". Before this, `/process` keyed the rows by the ALTO's `PHYSICAL_IMG_NR`
  (position 3 of a PDF labelled `i, ii, 1` landed on a row "3"), merged instead of replacing (the converter's lines
  past the OCR line count stayed on the page), wrote the ALTO's `source` onto the PDF's, and any one flagged page
  opened every page; the hub's fan-in refused the result.
* **`/process` (`service/text_api.py`):**
  * `page`, a new optional form field: the record's key for the page. Without it, the ALTO page's
    `PHYSICAL_IMG_NR` is mapped through `pages[].page_index` (never matched to a label by its number).
  * `_ocr_handoff_target()` decides the page before any model runs: 422 for a page the record lacks or does not
    flag, a multi-page ALTO with `page`, `page` without a record or with a document upload, `page` on a record
    that flags nothing. A JSON/text upload on a flagged record needs `page`; without it nothing is written.
  * The page's `pages[]` row gets `quality_score`, `quality_band` and `ocr.engine` (`_ocr_engine()`: the engine
    the ALTO names, `service/utils.parse_alto_software` + `text_formats.producer_origin`, else the configured ALTO
    origin). The response gains `ocr_handoff` (`page`, `lines_replaced`, `lines_written`).
* **`document_hook.write_document_block()`**, the one write path of the service and the batch stages:
  * on a record that flags pages, only those pages' rows are written (`handoff_pages`, `record_page_key`),
    their `lines` replaced through the hub's new `DocumentRecord.replace_page_rows()`, and the page row limited to
    `HANDOFF_PAGE_FIELDS` (quality, `ocr`); `content`, `tables`, other pages' rows are held back, one warning;
  * `ocr_pages` names a page to re-acquire even with no line (an empty OCR pass);
  * a `source` whose origin names another originator than the record's is not written (an OCR of the
    original's pages is another file); `foreign_origin()` no longer abstains for the hand-off.
* **Shared modules (re-vendored, hub round of 2026-10-05):** the per-page hand-off and `contribution:
  "ocr-handoff"` (fan-in accepts it while a page is flagged), `pages[].text_layer` in the schema, and
  `source_digest_mismatch` in the reason registry. `service/openapi.json` regenerated: additive, compatible with
  `v1.9.0-beta`.
* **Tests:** `tests/test_ocr_handoff.py` (18: the merge and its stamps, the page mapping, the 422s before
  inference, the empty pass, the engine fallback, the JSON case, an OCR record's `page`, the fan-in, the batch
  path). Full suite 2037 passed.
* **Docs:** `service/README.md` (§ Merging an OCR'd page into a born-digital record), README and
  `docs/text_inputs.md` (the hand-off paragraphs), CONTRIBUTING row; `setup/para_config.txt` and `CITATION.cff` at
  `v1.9.1-beta`.
* Tag: `v1.9.1-beta` (drafted here as `v1.10.0-beta`; the maintainer set the number). Pushed as `173c3a1`, without the
  drafted `tests/test_ocr_handoff.py`.

## 2026-10-05 (evening) — Tag lines corrected; the W4 API tests are missing
* Two 2026-10-05 entries now say what shipped:
  * the alignment with digital-convert (eight formats), pushed as `2464756`;
  * W4, tagged `v1.9.1-beta` (drafted as `v1.10.0-beta`), pushed as `173c3a1`.
* **`tests/test_ocr_handoff.py`, drafted with W4, is not in the repository.** The hand-off is tested at the
  shared-module level (`tests/test_document_originators.py`, vendored from the hub), but no test calls `POST /process`
  with `page=`. This is tracked on atrium-digital-convert#4.

  Files delivered in chat; pushed as `98820b4`.

## 2026-10-07 — The W4 API tests; the port guard
* **`tests/test_ocr_handoff.py` (new, 17 tests):** the tests drafted with W4 and never pushed (2026-10-05, evening),
  against `v1.9.1-beta`'s code:
  * the flagged page's lines replaced; every other page, `content` and the original's `source` kept;
  * the page row's quality and `ocr.engine` (the ALTO's software, else the configured ALTO origin), the
    `ocr-handoff` stamps, `ocr_handoff` in the response, `paradata`'s `@id` = the stamps' run_uuid;
  * `PHYSICAL_IMG_NR` mapped through `page_index`; the empty OCR pass; a JSON upload with and without `page`;
    `page` on an OCR record; the fan-in (`merge_document_records`);
  * the 422s before inference: a page the record lacks or does not flag, a multi-page ALTO, `page` without a record
    or on a document upload, a record that flags nothing;
  * the batch path: `write_document_block` keys by position, holds back unflagged pages, and refuses `ocr_pages`
    the record does not flag.
  * Mutation-checked: skipping the flagged-page check, merging instead of replacing, and ignoring the ALTO's
    software each fail tests.
* **`tests/test_service_entrypoint.py`:** `test_api_entrypoint_does_not_hardcode_the_port` and
  `test_main_block_reads_the_deployment_environment` (atrium-project#58), as the other five tool repositories have
  them. A `--port` baked into the `api` ENTRYPOINT fails the first.
* **Checks:** `-m "not slow"`: 2050 passed, 11 skipped, 2 xfailed; ruff clean.

  Files delivered in chat; pushed as `8bb4c91`.

## 2026-10-07 (later) — A malformed ALTO is a 422; the category doc closes its open asks
* **A malformed ALTO upload answered 200 with no lines.** `parse_alto_xml_lines()` returned `([], [], (0, 0))` for
  broken XML, a file with no `<Page>` and a non-numeric page size, which is also what a blank page looks like, so
  `POST /process` with `task_type=alto` (or an ALTO that the sniffer let through) came back as an empty success. A
  JSON upload that does not parse was already a 422.
  * `service/utils.py`: `AltoUnreadable(ValueError)`, and `parse_alto_xml_lines(path, *, strict=False)`. Lenient stays
    the default, so every other reader of the function is unchanged; `strict=True` raises on the three cases.
  * `service/text_inference.py`: `process_alto` parses strictly, before any model is touched. A page that is ALTO but
    has no text still returns `cleaned_lines: []`.
  * `service/text_api.py`: the alto branch answers `AltoUnreadable` with 422, `cause: "malformed"`, detail
    `malformed: the ALTO upload cannot be read: …`, as the JSON branch does. The exception is imported from
    `service.utils`: `text_inference` imports its parser from that path, and a class matched by identity must be the
    one that raised.
  * Spec unchanged (`atrium_openapi.py check`: current); `service/README.md` names the case in both places that list
    the 422s.
* **Tests (11 new):** `tests/test_service_utils.py` (strict raises for broken XML, no page, bad size, an empty file;
  a blank page and valid ALTO are unchanged), `tests/test_text_inference.py` (`process_alto` raises without any model;
  a blank page is an empty result), `tests/test_service_api.py` (422 for a truncated, a non-ALTO and an empty upload,
  with the real parse; a blank page is still 200), `tests/test_api_contract.py` (the 422 conforms to the published
  schema). The four API tests fail on `test` (`8bb4c91`) and pass now.
* **`docs/categorization_logic.md`** (ocr-postprocess#1, #2, #5):
  * `/score_record` joins the callers of the one scoring step, with what it does to a born-digital record's lines;
  * a closing section: the two orderings the constants must keep (`CATEG_TRASH_SCORE_MAX < CATEG_NOISY_SCORE_MAX`,
    `SHORT_PPL_CAP < PERPLEXITY_THRESHOLD_MAX`) and that only `tools/recategorize_from_csv.py` enforces them, where
    the two opening prompts of #1 landed (`ldl_fuses`, `sym_count`, the trust score), and that the semantics are
    frozen for the pilot while gold validation (#4) is deferred.
  * Not done, on purpose: refusing a bad ordering at import. `tests/test_config_constants.py` sets `SHORT_PPL_CAP`
    above the threshold to test the reader, and a failure at import would also stop stage-16 runs that vary constants
    through `ATRIUM_TEXT_UTILS_*`. A choice for the time-box release, not a fix to slip in.
* **Checks:** full suite 2083 tests, 0 failures, 15 skipped (PIL, sklearn, optuna, SALib and korektor are not in the
  test venv); ruff check and format clean.
* The 16 October time-box release (#1, #2, #3, #5) is the maintainer's; the version bump and its CONTRIBUTING row are
  not made here.
* **Dev logs:** the pairs of #1 to #5 refreshed. #6 was closed today (14:05); its pair can be deleted.

  Files delivered in chat; pushed as `b09fc38`.

## 2026-10-09 — The record's `quality_summary` (atrium-project#73 R6); v1.10.0-beta
* **`document_hook.py`:** `_set_quality_summary()` sets the block to `atrium_document.quality_summary()` of the record
  as written. `write_document_block()` calls it when the call wrote `pages` or `lines` (after the §1a guard, so a
  born-digital record whose OCR rows were dropped gets none); `write_scores()` always. That covers `/process`,
  `/score_record` and every batch stage. The block is this repository's on every origin (`BLOCK_OWNERS`), so a
  scored born-digital record carries one, its `Garbage` / `Inverted` lines counted in `by_categ`.
* **Tests:** `tests/test_quality_summary.py` (8): an OCR write, a later stage recomputing it, a write without pages or
  lines, the guarded born-digital write, `write_scores()` and `/score_record` on a born-digital record, determinism, an
  OCR record re-scored.
* **Docs:** README "Document record schema", `service/README.md` (`document_json`, `/score_record`).
* `atrium_document.py`, `atrium_document.schema.json`, `service/atrium_service.py`,
  `tests/test_document_originators.py` and `tests/test_schema_freeze.py` re-vendored from the hub;
  `service/openapi.json` regenerated.
* **Version `v1.10.0-beta`:** `CITATION.cff`, the `CONTRIBUTING.md` row, `setup/para_config.txt`, the spec's
  `info.version`. It can be the 16 October time-box release (#1, #2, #3, #5).
* **Checks:** 2091 passed, 11 skipped, 2 xfailed; ruff check and format clean; spec current; image closure OK.

  Files delivered in chat; pushed as `9060c22`, tagged `v1.10.0-beta` at `95fc0c0`.

## 2026-10-16 — v1.12.0-beta: the production-readiness review (#5), #1 closed
* **The API pre-filters like the batch path:**
  * `/process` and `/score_record` answer a numeric, code-like or blank line `Non-text` or `Empty` (score 0.0, language
    `N/A`) without a model call, and score the rest on the repaired text;
  * a page's score averages `Clear`, `Noisy` and `Trash` only;
  * batch output is unchanged, so `DOC_LINE_CATEG_1210` stays valid.
* **Robustness:**
  * a perplexity pass that runs out of memory is split and retried (`PPL_BATCH_LINES` default 32, as
    atrium-digital-convert#5 needs);
  * the service serialises its GPU work, and `GET /health?deep=true` fails while a model is missing;
  * each batch CSV is written as `.part` and replaced atomically;
  * the batch entry points exit non-zero on an aborted stage, a lost GPU, all documents failing, or a missing input.
* **Documentation:** `docs/categorization_logic.md` was rebuilt to the code and pinned by
  `tests/test_categorization_walkthrough.py` (79 model-free tests; the worked-example table is generated from them).
  README Step 4 was restructured. Thresholds, weights and word lists are unchanged.
* **Comments** on #2 (the July and June items answered) and #5 (two findings; motyc asked to confirm). #1 was
  closed the same day.

  Pushed as `fd15701`, tagged `v1.12.0-beta`; `5c97383` fixed the GitHub Actions tests.

## 2026-10-18 — The #2 and #5 pairs consolidated
* **The pairs were last refreshed on 10-07** and still used atrium-alto-postprocess's numbers (#3 for calibration, #4
  for documentation, #30 for the 2010+ round) and linked exports that no longer exist (`issues/2026-04-17.3…`,
  `issues/2026-05-28.4…`). Each now has one header, one Status, one "Where it stands — 2026-10-18" and a short History,
  in this repository's numbering.
* **#2:**
  * `v1.10`–`v1.12` and #3's close (`DOC_LINE_CATEG_1210`, 10-12);
  * the 10-16 answers to the 2 July and 20 June items;
  * the accuracy against the labels, about 75 % (507 / 2,067), inside the 70–80 % AMČR accepted;
  * left: Dana's 👍 on `LANG_REMAP_ALWAYS`, the close, the FileSender hand-over of the 1210 outputs.
* **#5:** the rebuilt document and its tests, and the two findings (the 0.80 clamp; Czech-first heuristics on foreign
  lines, pinned as `known_limit`). Left: motyc's read, then the close.
* No code change. No new comment is needed: both questions were asked on 10-16.

  Files delivered in chat.

## 2026-10-20 — v1.12.1-beta: the images v1.12.0-beta never got
* **Found while checking the releases:** `v1.12.0-beta` has its GitHub release but no image. Its Docker run
  (38900467879) stopped at `build / test`: `test_categorization_walkthrough.py` compared the walkthrough table of
  `docs/categorization_logic.md` character by character, the table had been re-aligned, and so `build-and-push`
  never ran. `ghcr.io/ufal/atrium-ocr-postprocess{,-api}:1.12.0-beta` do not exist; `latest` is still `1.11.0-beta`.
  The test compares cells since `5c97383`, after the tag.
* **`v1.12.1-beta` prepared** on the current code: `setup/para_config.txt`, `CITATION.cff`, the spec (version only),
  the CONTRIBUTING row. Nothing else changes. Checks: 2,260 passed (fast suite), `check_version` agrees.
* **#5:** motyc (10-19) finds its scope fulfilled, moves readability to atrium-project#79 and agrees to close it.
  Dev logs `{5}` updated.

## 2026-10-21 — The documentation pilot of atrium-project#79
* `README.md` from 1,177 lines to 127: what the tool does, inputs and outputs, a quick start with the expected
  result, how it works, limits, a map of the documentation.
* New pages: `docs/usage.md`, `docs/configuration.md`, `docs/development.md`, `docs/reference/` (the rules, the
  outputs, the paradata), `docs/evaluation/categorization.md`, `docs/decisions/2026-10-categorization.md`.
  `docs/categorization_logic.md` is now the explanation; the full rule reference moved to
  `docs/reference/categorization_rules.md`. `service/README.md` follows the runbook outline (atrium-project#77).
  Nothing dropped; the map is in the hub (`agent_dev_logs/plans/79.ocr_relocation_map.md`).
* Links: 13 broken anchors repaired, 21 incoming links repointed; `tests/test_categorization_walkthrough.py` reads
  its examples from the reference page.
* **Checks:** 2,261 passed, 10 skipped; the hub's `docs_check.py` and `runbook_check.py` pass on this repository.

## 2026-10-22 — #8: category ratios in the page statistics; the corpus rerun prepared
* **`aggregate_STAT.py`:** `clear_rat`, `noisy_rat`, `trash_ratio`, `non-text_rat` (the category over the lines that
  are not `Empty`) and `empty_rat` (over all lines), after `Empty`, rounded to 4 places, an empty cell where the
  denominator is 0. One column list, `PAGE_STATS_COLUMNS`, for both paths of `_sum_metrics`. Every other column is
  computed as before (checked on the sample line CSVs against the code of `107e279`).
* **Tests:** 8 in `tests/test_aggregation.py`, 7 in the new `tests/test_page_stats_check.py`.
* **Samples:** the six `DOC_LINE_STATS*/` files regenerated; they were stale against the committed line CSVs (one
  page's counts, `avg_quality_score` on four, the `_gpt` set from the older, rounding aggregator). The
  `*_SHORT.csv` excerpts stay, noted as an older run.
* **Docs:** `docs/reference/outputs.md` (the columns, formulas, undefined cases); `docs/usage.md` no longer says the
  averages are rounded (they are not); `data_samples/README.md`.
* **The rerun, for the cluster:** `tools/page_stats_rerun.sh` (SLURM) aggregates `../{ARUP,ARUB}/DOC_LINE_CATEG_1210`
  into `*_1210r` outputs beside the 10-12 ones; `tools/page_stats_check.py` compares them and writes
  `page_stats_1210r_report.md`. Dry-run on a mock layout: PASS, and a second submission is refused.
* **Also:** `pillow>=13.0.0` (carried over from the hub's E2E floor); the README acknowledgements name LINDAT/CLARIAH-CZ
  and AIS CR (atrium-project#79); the re-vendored `atrium_vocab.py` and shared tests (atrium-project#51); the
  scheduled smoke reports through the hub's lane notifier (atrium-project#81).
* No release: it follows the rerun's reports. Dev logs `{8}` written.

## 2026-10-22 (evening) — #8: the rerun job finds the collections from any checkout
* Job 7271655 ran from `/lnet/work/projects/atrium/GITHUB/atrium-ocr-postprocess` and stopped on both collections
  (`../ARUP/DOC_LINE_CATEG_1210: not found`): the job read them next to the checkout, as `alto_util` has them. Nothing
  was written.
* `tools/page_stats_rerun.sh`: `DATA` (default `/lnet/work/projects/atrium`) holds the collections; the checkout is
  the folder `sbatch` runs from (`SLURM_SUBMIT_DIR`, or `REPO`); the environment is the one active at submission,
  else `venv-ocr`, `venv-lang` or `venv` in the checkout, and a job without one stops with exit 2. Dry-run on a
  `GITHUB/` layout: PASS on both collections; a submission from outside a checkout is refused.

## 2026-10-23 — #8: one suffix for the ratio columns
* David's note on the issue: the names mixed `_rat` and `_ratio`, as Dana wrote them. They are now `clear_ratio`,
  `noisy_ratio`, `trash_ratio`, `non-text_ratio` and `empty_ratio`, the suffix the table's other ratios already
  have (`avg_vowel_ratio`, `avg_rot_ratio`, `ch_ratio`). No release or hand-over carried the short names, so no
  alias is kept.
* `aggregate_STAT.py` (`RATIO_COLUMNS`, `EMPTY_RATIO`), the two test files, the six sample stats (regenerated; the
  header line is the only difference), `docs/reference/outputs.md`, the rerun job's header. A new test holds the
  rule: each ratio column is its category in lower case, then `_ratio`.
* `docs/reference/outputs.md` also says that `clear_ratio` is not the Clear share the page rules of
  `classify_TEXT.py` test (they leave `Non-text` lines out of the denominator).
* The corpus rerun writes the new names; an output written before the rename is removed first. Dev logs `{8}`
  updated.

## 2026-10-25 — The ORCID and the licence wording; the release gate (atrium-project#13, #6, #81)
* **Shared modules (hub re-vendor, atrium-project#13, #6, #79):** `atrium_rocrate.py` writes David Novák's
  correct ORCID (`0000-0001-6592-6291`) as a tool creator in every crate; `atrium_document.schema.json` describes
  `provenance.license*` as calculated from the components, not the output's licence (descriptions only, no
  `POST_FREEZE_CHANGES` entry); an `atrium_vocab.py` comment names page-classification's new categories page.
  `service/openapi.json` regenerated: description-only, and the `x-atrium-record-schema` digest.
* **`CITATION.cff`:** the ORCID corrected; each author's affiliation in its ROR name (Charles University;
  Czech Academy of Sciences, Institute of Archaeology, Prague). Authors unchanged until they confirm (#13).
* **atrium-project#81:** `release.yml` gains the `image` job (the hub's `docker-tool.reusable.yml` with this
  repository's `docker.yml` inputs and `release-gate: true`), the `simulate-probe-failure` dispatch input, and
  `images.json` in the release; `docker.yml` no longer runs on tags. It takes effect at the next tag, after
  digital-convert's dispatched demonstration. No version bump.
* **Pilot:** the runbook is on `test` only (v1.12.1-beta predates it); the hub's pilot page links it at `f7341b4`
  until the next release, which also carries #8's `*_ratio` columns.
* **Checks:** the suite passes (exit 0); OpenAPI check current.

## 2026-10-26 — Triage (atrium-project): the README's SSHOMP record; #8's open boxes
* **README** ("Where it fits in ATRIUM"): links the SSH Open Marketplace record `YParYU`, as the nlp-enrich,
  page-classification and translator READMEs already do (atrium-project#4).
* **#8:** the corpus rerun ran on 10-23 and passed `tools/page_stats_check.py` in both collections (ARUP 65,423
  documents, 623,953 pages, one empty CSV skipped; ARUB 47,677 documents, 602,396 pages): the old columns and pages
  unchanged, every ratio its counts' quotient. The reports, printed on the cluster by a helper delivered in chat, give
  the comment that closes boxes 10–11. The body's definitions table still shows the `_rat` names. Dev logs `{8}`
  updated.

## 2026-10-26 — v1.13.0-beta: the command line and the service read and return alike (atrium-project#72)
* **Shared code:** `text_util.merge_split_words` (the split-word merge of `classify_TEXT.py`, now on every
  `/process` path), `page_split.json_pages` (the batch split's paging, in memory) and the new `record_scoring.py`
  (the selection, mapping and write of `/score_record`, with `page_records_from_lines` moved there from
  `service/text_api.py`, which keeps the old names as aliases). `record_scoring.py` joins
  `.github/production-image.json`.
* **`/process`:** a text with form feeds and a JSON of several pages come back page by page (`page` on each line, a
  `pages` summary of `AltoPage` shape) and accrete per page; `page` with such an upload is a 422 before inference.
  New opt-in fields: `reading_order=layoutreader|alto` (ALTO; `alto` runs no LayoutReader and logs no
  `layoutlmv3`) and `include_record` (a new record when none is sent; none for a born-digital upload).
* **`score_record.py`:** `POST /score_record` on the command line, over files or folders, in place or into
  `--out-dir`, `--scores` for the answer, a paradata file; `TextModelManager.load_models(layout=False)`.
* **Kept, documented and pinned** (`docs/usage.md` "The command line and the service",
  `tests/test_cli_service_parity.py`): blank lines (the batch keeps `Empty` rows, the service drops them; open
  question in #72), the page `quality_score` mean (Clear+Noisy vs Clear+Noisy+Trash), the document passes, the
  paradata file vs `CreateAction`. `docs/reference/outputs.md` no longer says the service returns the CSV's fields:
  a mapping table replaces the claim.
* **Release:** v1.13.0-beta in `CITATION.cff`, `setup/para_config.txt` and the regenerated spec; the
  `CITATION.cff` schema reference corrected to version 1.0 (2026-09-25) with the hub's authors (#13).
* **Checks:** 2298 passed, 12 skipped (GLM, torch, korektor, optuna/SALib), 2 xfailed; the new parity test 14/14;
  ruff clean on the changed files (two
  earlier I001 findings in `tests/test_sweep_backends.py` and `tools/run_ablation_study.py` are untouched);
  `check_version.py`, `docs_check.py` and `image_closure.py` OK.

## 2026-10-27 — v1.13.1-beta: the release v1.13.0-beta did not get (atrium-project#72, #81)
* **Why no release:** the v1.13.0-beta tag pushed both images, but "Verify bundle is self-contained" failed:
  `record_scoring.py` (imported by `service/text_api.py` and `service/text_inference.py` since v1.13.0) was not in
  `release.yml`'s `cp` list. The follow-up commit `3406663` added `score_record.py` (the command line) to
  `.github/production-image.json` instead, which the service does not reach, so Workflow Policy Lint failed on
  `test` ("declared in `core` but `service/text_api.py` no longer reaches it").
* **Fixed:** `record_scoring.py` in the bundle, `score_record.py` out of the production image list.
  `tests/test_release_bundle.py` (the same file as page-classification's) applies the release's closure rule on
  every push; without the fix it fails with the release's own message. A local replay of the packaging and the
  check passes; `image_closure.py` passes.
* **Release:** v1.13.1-beta in `CITATION.cff` (dated 2026-10-27), `setup/para_config.txt` and the regenerated spec
  (version only). Docs reviewed against the code: no change needed (`docs_check` OK).
* **Checks:** 2300 passed, 12 skipped (GLM, torch, korektor, optuna/SALib), 2 xfailed; ruff clean on the new file;
  `check_version.py` OK.

## 2026-10-28 — Documentation review: the licence label, no decorative emoji (atrium-project#79, #6)

* `docs/reference/paradata.md`: "Output licensing" becomes "The licence label of a run", with the wording agreed on
  22 October in atrium-project#6 (the computed `license` summarises the components a run used; it is not the licence
  of the outputs, whose rights AMČR states for the pilot). The "under review" callout is replaced by that statement;
  the mechanism and the component table are unchanged. The one link to the old anchor is updated.
* No decorative emoji (hub `docs/documentation-style.md` rule 3): the quality categories in CONTRIBUTING, the
  "Answered" marker in `docs/decisions/2026-10-categorization.md`, the "Superseded" markers in `tools/SWEEP_NOTES.md`,
  the "drafted" status column in `tools/quality_model/README.md`, the © of the footer. Two tables re-padded.
* No release (documentation only); it rides the next tag. `docs_check.py` and `runbook_check.py` OK.

## 2026-10-28 (round 2) — v1.14.0-beta: the same lines and page score on both sides (atrium-project#72)

* **The decision:** David (atrium-project#72, 28 October) asked for one behaviour and slightly preferred keeping the
  blank lines. Both sides now keep them wherever the batch does, and number them.
* **ALTO, `reading_order=layoutreader`:** `process_alto` keeps the blank lines `post_process_text` puts at a
  paragraph break (a gap of more than 1.5 line heights, or a jump up the page); each is an `Empty` entry and counts in
  `line_num`, as in the page text `classify_TEXT.py` reads.
* **ALTO, `reading_order=alto`:** it kept the ALTO order but joined the lines as the LayoutReader path does; the
  batch `--method alto-tools` puts a blank line before each `<TextBlock>` and joins a hyphenated line to the next, so
  the lines differed. The service now runs the vendored alto-tools extraction over its hardened lxml parse
  (`alto_tools_text`), and `extract_ALTO_2_TXT._dehyphenate` moved to `text_util.join_hyphenated_lines` for both.
  An ALTO namespace alto-tools does not register is a 422 there (the batch skips the page). `alto_tools.py` joins
  `.github/production-image.json` and the release bundle, with `LICENSES/alto-tools-Apache-2.0.txt`.
* **Text-lines inputs** (plain text, documents): both drop blank lines by default; the service now reads
  `[TEXT_INGEST] KEEP_BLANK_LINES` too (it always dropped them, on the stale ground that a blank line would reach the
  perplexity model; the pre-filter answers it `Empty`), and drops a page's trailing blank lines as
  `extract_TEXT_2_TXT.py` does (`shaped_page`).
* **A page's `quality_score`:** `record_scoring.page_records_from_lines` (`/process`, `/score_record`,
  `score_record.py`) averages the `Clear` and `Noisy` lines, as `aggregate_STAT.py` does for the collections; it
  averaged `Trash` too. A page of `Trash` alone has a band and no score on both sides.
* **Tests:** `tests/test_cli_service_parity.py` runs the batch stages themselves (text_split → text_stats_create →
  extract_TEXT_2_TXT with and without `KEEP_BLANK_LINES`; `extract_ALTO_2_TXT.extract_single_page`; the LayoutReader
  script's own `parse_alto_xml`/`post_process_text`, loaded without torch) and compares `(page, line_num, text)`
  with the service; the two pinned differences are gone. Six of its tests fail on the previous code.
* **Docs:** `docs/usage.md` (the table, and what a blank line is), `service/README.md`, `README.md`,
  `docs/reference/outputs.md`, `docs/categorization_logic.md`, `docs/text_inputs.md`, the `[TEXT_INGEST]` comment of
  `setup/config.txt`; the regenerated spec (version and two descriptions).
* **Checks:** 2307 passed, 12 skipped (GLM, torch, korektor, optuna/SALib), 2 xfailed; ruff and ruff format clean on
  the changed files; `check_version.py --tag v1.14.0-beta`, `docs_check.py`, `runbook_check.py`, `image_closure.py`
  and the bundle test OK.

## 2026-10-29 — v1.15.0-beta: the batch and the service end alike at the edges (atrium-project#72, #77)

* **How it was checked:** `tests/test_cli_service_parity.py` runs the batch scripts' own functions (loaded without
  torch) beside the service on the same inputs; four cases are added, each failing on the previous code: an ALTO
  without `<Page>` size and with a word without coordinates; a LayoutReader that runs out of memory at every window;
  a page's `quality_score` from `aggregate_STAT._page_records_from_stats` and `record_scoring.page_records_from_lines`
  on the same lines; the perplexity model a config names.
* **Batch:** `extract_LytRdr_ALTO_2_TXT.parse_alto_xml` reads a missing size or coordinate as 0, as
  `service/utils.parse_alto_xml_lines` does (it dropped the page, or the String). At the smallest LayoutReader window
  the page keeps the ALTO's order, as `service/text_inference._run_layout_reader` keeps it (it returned False and
  the page's text was lost). `aggregate_STAT` writes a page's `quality_score` to 4 decimals, as `record_scoring`.
* **Service:** `text_inference.ppl_model_name()`: `GPT2_MODEL_NAME`, else the config's `[CLASSIFY] MODEL_NAME`, else
  Qwen2.5-0.5B (a model set in config.txt reached the batch only). `/info`'s `line_fields` adds `original_lang`,
  `orig_lang_score`, `page`, `page_label`; the `/process` description and `ProcessLine`'s `line_num` and `perplexity`
  say what they are now; the "one request = ONE page" comment is corrected. The web pages (`frontend`,
  `frontend-lindat`) average Clear and Noisy lines, as the API and `aggregate_STAT` (Trash counted), and `index.html`
  names the batch's real page-statistics file.
* **Docs:** the parity table of `docs/usage.md` gains ALTO without coordinates, LayoutReader out of memory, its
  windows, the perplexity model, the perplexity batch, the page blend, `--source-origin`, `--force-single-page`,
  `page`, a compressed ALTO (the shared reader on both sides: the ALTO stages take `*.xml`); README and the service
  README on the GPU (the service runs on one when present).
* **Release:** v1.15.0-beta in `CITATION.cff` (2026-10-29), `setup/para_config.txt`, the regenerated spec;
  CONTRIBUTING row.

## 2026-10-29 (evening) — v1.15.1-beta: a record that cannot be added to is refused (atrium-project#72)

* **Shared modules** (re-vendored from the hub with `scripts/revendor_shared.sh`): `atrium_document.py` raises
  `InvalidRecordError` when a list block the merge adds rows to is not a list of objects, before anything is written,
  and `service/atrium_service.py` answers it with 422 `invalid_record`. Here that is `pages` and `lines`, on
  `/process` and `/score_record` alike. The spec's registry text names the case, and the `invalid_record` row of
  `service/README.md` names `pages` and `lines`.
* **CI:** the hub's workflows are pinned to the commit that carries the modules (the maintainer's pin move; the Trivy
  database retry of `b07090f` is already in).
* **Release:** v1.15.1-beta in `CITATION.cff`, `setup/para_config.txt`, the spec's version; CONTRIBUTING row.
* **Checks:** 2307 passed, 11 skipped, 2 xfailed (without torch); pre-commit clean.

## 2026-11-02 — The calculated licence out of the docs (atrium-project#6)

* **`docs/reference/paradata.md`:** "The licence label of a run" becomes "The components a run lists": the
  component table stays, the baseline/escalation sentences go, and a note links the hub's "old field to ignore".
  The page title says "component licences". `docs/usage.md`'s three "effective/merged license" passages list
  components instead (motyc, 10-29: "Even a warning can be missleading").
* **Checks:** 2311 passed, 14 skipped, 2 xfailed, as before.

## 2026-11-02 — atrium-project#79 phase F, tool round: the docs for each kind of reader

Documentation only; no code, test or configuration change.
* **F3:** `docs/development.md` § Working records is the one Markdown pointer into `agent_dev_logs/`; other pages cite
  the issue. CONTRIBUTING's documentation table follows the hub template.
* **F4:** H1 "ATRIUM ocr-postprocess: OCR text lines sorted into five quality categories" (CONTRIBUTING's title follows); the opening is 76 words; the former-name paragraph moved to `docs/development.md`.
* **F5:** the runbook follows the template's order, with "At a glance" under Start and "Shutdown behaviour"; tracker
  shorthand and version history are out of its running text. It gains Endpoints, How it works and Tests; "Hardware and model notes" folds into At a glance and Models and caches.
* **F6/F7:** task headings on `docs/usage.md`; "In short" on the evaluation and decision pages, with Decision · Status · Why · Consequence; sentence passes (the decision page 24.7 → 18.0, `categorization_logic.md` 20.6 → 16.1). `categorization_rules.md` is unchanged.
* **Map:** the hub's `agent_dev_logs/plans/79.F-relocation_map.md` § atrium-ocr-postprocess (every moved block, corrected facts,
  renamed anchors).
* **Checks:** `docs_check` and `runbook_check` pass; 2311 passed, 14 skipped, 2 xfailed, as at the head.

## 2026-11-03 — What the green CI runs on the 11-02 `test` head hid (atrium-project, CI audit)

* **uvicorn gets the configured log level:** `uvicorn.run(…, log_level=…)` in `service/text_api.py`. Under `LOG_LEVEL=WARNING` uvicorn still logged its start-up lines and the access log, and the hub's probe, which read only the service's own format, reported none.
* **`tests/test_extract_llm_alto.py`:** its six helper tests skipped in every lane. Other test modules leave empty placeholder modules for torch, tqdm, fasttext and transformers in `sys.modules`, so the import failed even where the libraries exist. The file now sets the placeholders aside for its one import and puts them back.
* **`setup/requirements-test.txt`:** `httpx2` beside `httpx`. `tools/quality_model/correct.py` calls httpx.
* **`scheduled-smoke.yml`:** installs `setup/requirements-finetune.txt` (the slow training test needs scikit-learn) and lists skips (`-rs`).
* One pandas `inplace=` gone from `tests/test_page_stats_check.py`; pre-commit `ruff-check`.
* **Checks:** 2311 passed, 14 skipped, 2 xfailed without torch, as before; with torch, 2318 passed (+6, plus one slow test). `uvicorn.run` receives WARNING under `LOG_LEVEL=WARNING`.

## 2026-11-03 — v1.15.2-beta

* **Version:** v1.15.1-beta → v1.15.2-beta in `setup/para_config.txt`, `CITATION.cff`, `service/openapi.json`. `CITATION.cff` `date-released` 2026-11-03.
* **CONTRIBUTING.md:** the release row. It covers the 11-02 licence wording (atrium-project#6), the documentation
  round (#79) and the 11-03 CI fixes, with the hub's workflows pinned to `6a10787` (the pin sweep, committed
  before this one).

## 2026-11-03 (evening) — The torch download retries; the hub pin moves again

* **`Dockerfile`:** the pip install that fetches torch from download.pytorch.org gets up to three attempts, 20 s
  apart. The base stage's `ENV` sets `PIP_DEFAULT_TIMEOUT=60`, so a stall may last 60 s instead of pip's 15.
  On 11-03 keyword-extract's `llm` build failed on "Read timed out" at 25.7 of 196.2 MB of the CPU torch wheel.
  `PIP_RESUME_RETRIES` would not help here: the `python:3.11` images ship a pip that predates it.
* **Hub pin:** the callers move to the hub commit that turns the build cache off on tags (a tag run cannot read
  the `test` caches) and lists each CRITICAL and HIGH finding in the scan summary.

## 2026-11-04 — v1.15.3-beta prepared: no licence asserted on a crate (atrium-project#6)

* **Shared modules (atrium-project#6, step 1 of the rights proposal; re-vendored from the hub, byte-identical):**
  * `atrium_rocrate.py`: a document or run crate's root `license` names `#no-licence-asserted`, a contextual
    entity that asserts nothing (the rights depend on the source and on AMČR's permission). The calculated
    licence is no longer exported as the crate's. A fragment carries no licence entity; `--wrap` gives its stub
    root `#no-licence-asserted`.
  * `atrium_document.py` and the schema: a record marks its calculated `provenance.license` with
    `provenance.license_basis: "calculated"` (declared, optional, `calculated` only; registered in
    `tests/test_schema_freeze.py`). `service/openapi.json` carries the new record schema.
  * `para_licenses.py`: the notes list the components and say that no output licence is asserted; the
    "Effective output license is X, the most restrictive among N" sentence is gone.
  * Tests: `tests/test_atrium_rocrate.py`, `tests/test_document_originators.py`, `tests/test_schema_freeze.py`.
* **The red scheduled lane (#9):** `setup/requirements-finetune.txt` asked for `scipy>=1.18.1`, which needs
  Python 3.12; the lane runs 3.11, and it has installed that file since the 11-03 CI audit, so the run of 11-04
  (41764533125) failed at install. Now `scipy>=1.17.1,<1.18` (1.17.1 is the last release for 3.11), and
  `.github/dependabot.yml` ignores scipy >= 1.18 beside numpy. `numpy>=2.4.6` gets the same `<2.5` cap in
  `setup/requirements.txt`, `service/requirements.txt` and `setup/requirements-test.txt`: numpy 2.5 needs 3.12
  too, and only the Dependabot ignore protected it. The capped set resolves on Python 3.11
  (`pip install --dry-run --python-version 3.11`). Close #9 after a dispatched green run.
* **`run_pipeline.py`:** the summary prints the run's component count (`license_detail.components`) instead of
  "Effective output license".
* **Version v1.15.3-beta** (prepared, not tagged): `setup/para_config.txt`, `CITATION.cff` (`date-released` 2026-11-04), `service/openapi.json`; the `CONTRIBUTING.md` row.
* **Yours:** push the hub first and move `v1` to it; then, in this repository, run
  `python3 scripts/pin_hub_reusables.py --sha <that commit>` from the hub so the pins and these copies land in one
  commit (para-drift compares them with the hub at the pin); then tag.
* **Checks:** the suite on Python 3.11 with `requirements-test.txt` (the release lane, no torch): 2320 passed, 14 skipped, 2 xfailed; `tests/test_openapi_contract.py` 12 of 12 against the app; `check_version.py --tag` agrees; the shared selftests pass; ruff clean.

## 2026-11-04 (afternoon) — The pilot release out; records and comments aligned

* **Released:** v1.15.3-beta (10:00Z), the pilot release (atrium-project#77). The `scheduled-smoke` run dispatched after the fix (41821703975) is green with scipy 1.17.1 and numpy 2.4.6; #9 closed 11:34.
* **Hub pin:** the workflows move from `14110d7` to `51aad6c` (`v1`), with the Trivy scan's pause and the CVE gate's retry (atrium-project#81). No release; the next one carries it. `workflow_lint --require-sha-pins` OK; shared files in parity.
* **#6 wording:** a comment in `extract_ALTO_2_TXT.py` says "calculated licence label".
* **Records:** the header names the open issue (#4) and the pilot release.

## 2026-11-05 — Decision models on ambiguous lines: a plan (page-classification#58)

* **New:** `plans/decision_models.plan.md`. This repository's part of the decision-model plan anchored on
  page-classification#58.
* **The work:** an offline selector tags the lines the rule cascade is least sure of:
  * S1: short lines without Czech diacritics;
  * S2: 9a–9f red flags without a conviction;
  * S3: band edges;
  * S4: confident foreign lines read `Noisy`;
  * S5: document-pass overrides.
* **The models** (Clef, Clef-Flash, Strands Decider 2B) answer a `choice` over `Clear`/`Noisy`/`Trash`/`Non-text`
  into a sidecar `DOC_LINE_DECIDE/`.
* **The judge:** the `tools/gold/` verdict, with the gold set split by document.
* **No rule, column, record or default changes;** the pilot freeze holds. Which stage to call next stays a rule
  outside the tool.
* Not pushed: files delivered in chat.

## 2026-11-06 — v1.15.4-beta prepared: the batch image starts Galaxy's job script (atrium-project#66)

* **Why:** Galaxy starts a tool's container as `docker run … IMAGE /bin/sh tool_script.sh` in the job's working
  directory. The old relative ENTRYPOINT passed `/bin/sh` to the program as an argument (exit 2) and failed outside `/app`.
* **Change:** the hub-canonical `container_entrypoint.py` and its shared test, vendored by `revendor_shared.sh`; the
  ENTRYPOINT names the program by its absolute path: `base` → `/app/run_pipeline.py`. Arguments still go to the program; a first argument
  naming `sh`, `bash`, `dash`, `python` or `python3` runs as given. The pipeline still starts its stages by name from `/app`, so a Galaxy wrapper changes there before running it.
  `tests/test_batch_entrypoint.py` pins the stages; `ruff.toml` excludes the two vendored files from formatting.
* **Version v1.15.4-beta** (prepared, not tagged): `CITATION.cff`, `setup/para_config.txt`, `service/openapi.json`, the version
  examples in the docs; the `CONTRIBUTING.md` row; a paragraph on the entry point in `docs/usage.md`.
* **Yours:** push the hub commit with `container_entrypoint.py` and move `v1`; here, `python3 ../atrium-project/scripts/pin_hub_reusables.py --sha <v1>` committed with these files (para-drift checks the copy only at a pin that has it); push `test`; then `python3 ../atrium-project/scripts/tag_release.py v1.15.4-beta`, which tags the pushed HEAD only and pushes that one tag.

## 2026-11-06 (evening) — #10: the ambiguity selector, written (atrium-project#83)

* **Read:** the push of 16:53 (`aff72a0`: `10.plan.md`, `10.digest.md`); #10, opened 16:37 under atrium-project#83.
* **Written (not pushed):** `tools/decide_lines.py`, with `tests/test_decide_lines.py` (31).
  * It tags the S1–S5 lines from the production scorer: `_rescore_row` inside `rule_fire_capture()`, the loop of
    `tools/rule_coverage_report.py`.
  * S3 reads the score `categorize_line` receives before the clamp.
  * It counts `drift`.
  * `--gold` gives the rule's error per tag; `--workers` runs documents in parallel.
* **Checked:**
  * the new tests with `test_env_contract.py` and `test_workflow_layout.py`: 57 passed;
  * ruff;
  * `data_samples/DOC_LINE_CATEG/`: 13 lines scored, no drift, none tagged.
* **Records:** the #10 export; `plans/10.plan.md` and `digests/10.digest.md` (the numbers and links after the rename;
  the S3 and S4 rows as built).
* **Yours:**
  * push;
  * on the cluster, the selector over the gold set and `DOC_LINE_CATEG_1210` (Output A1);
  * the fixed #10 body and the comment for @DanaKriv, delivered in chat.
* Not pushed: files delivered as per-repo zips.

## 2026-11-08 — #10: every line's text quality, and the category on S1–S5 (atrium-project#83)

* **Asked (K4TEL, in session):** text only. Evaluate the quality of the text with the degradation options the rules
  already define (too many symbols and numbers, repeated characters, too few vowels, strange characters, misread
  letters, handwriting read wrongly, …) and a score. The category question stays, on the S1–S5 lines.
* **Written (not pushed):**
  * **`decision_client.py`,** vendored from page-classification (`39a7bea`, `v1.13.0-beta`):
    * pinned in `tests/test_vendored_decision_parity.py`;
    * `ruff.toml`: B905 ignored for the copy, which is excluded from formatting;
    * `DECISION_*` under `NOT_PUBLISHED`;
    * `decision_model` in `setup/para_config.txt`.
  * **`tools/decide_lines.py`:**
    * `--write-question-sets` writes `decisions/line_quality.v1.json` (10 factors, `f_foreign`, `quality`) and
      `decisions/line_category.v1.json`;
    * `--decide` (`--tags-only`, `--sample-rate`, `--resume`, `--served-on`) writes `DOC_LINE_DECIDE.csv` and its
      summary;
    * the selector's loop is now `scored_lines()`, shared by both modes.
  * **Tests:** `tests/test_decide_lines.py` (44).
* **Checked:**
  * the full suite: 2,385 passed, 12 skipped, 2 xfailed;
  * ruff;
  * `--decide` on `data_samples/DOC_LINE_CATEG/` against the fake server: 13 lines asked, 2 fast-track lines skipped.
* **Records:** `plans/10.plan.md` (Phase B rewritten), `digests/10.digest.md`.
* **Yours:** unpack and push; the comment for #10, delivered in chat. The scored runs wait for motyc's answer on
  where the gold lines may go (atrium-project#83).
* Not pushed: files delivered as per-repo archives.

## 2026-11-08 (round 2) — #10: the client's pin checked by the drift job (atrium-project#83)

* **CI on `59727f9`/`1aa48f2`:**
  * pre-commit: a blank line at the end of `DEVLOG.md`, fixed by K4TEL in `1aa48f2`;
  * API Meta-Contract: GitHub's 504 on release downloads (`v1.15.4-beta/openapi.json`), reproduced from here, an
    outage; re-run it.
* **Written (not pushed):** `.github/workflows/para-drift.yml` gains `vendored-from: atrium-page-classification`, so
  the drift job checks `tests/test_vendored_decision_parity.py` against page-classification at `39a7bea`. Without it
  the pin was never run there.
* **Checked:** the drift job's steps, locally: `vendored_pins.py list --owners atrium-page-classification`, then the
  pin test with page-classification at `39a7bea` beside it. 4 passed, no skips.
* **Yours:** push; re-run API Meta-Contract once GitHub's release downloads work.
* Not pushed: files delivered as per-repo archives.

## 2026-11-08 (round 3) — #10: review fixes to `tools/decide_lines.py` and its docs (atrium-project#83)

* **Written (committed locally, not pushed):**
  * **`tools/decide_lines.py`:**
    * `--accept-at`/`--review-below` outside [0, 1], or `--review-below` above `--accept-at`, stop the run before
      the first request (exit 2). `decision_client.lane()` raised only on the first answer, after the model call;
    * `--config` defaults to `LANGID_CONFIG`, else `setup/config.txt`, as the service and the batch stages read it
      (`default_config_path()`, the rule of `tool_limits.config_path()`, which is not imported: its import checks
      every limit variable). `tests/env_contract_data.py` lists no readers of `LANGID_CONFIG`; unchanged;
    * docstrings for the public functions.
  * **Tests:** `tests/test_decide_lines.py` (44 → 55): the thresholds, the `--config` default with and without
    `LANGID_CONFIG`, `--sample-rate` refused outside (0, 1] and asking the same share of lines through `main`.
  * **Docs:** `docs/usage.md` gains "Ask a decision model about lines" (the tags, the questions, the options, the
    lane rule, the outputs and the paradata) and names `DOCUMENT_SOURCE_ORIGIN` in the command-line column of
    "Where the input came from"; a pointer in `README.md` and `docs/development.md`; the `decision_model` row in
    `docs/reference/paradata.md`; the h4 under an h2 in `tools/quality_model/README.md` is an h3.
* **Checked:**
  * the fast suite without torch (the CPU wheel's index is not reachable from here): 2,390 passed, 11 skipped
    (torch, sklearn, optuna, SALib), 2 xfailed;
  * ruff; the hub's `docs_check.py`.
* **Yours:** push it together with the hub re-pin (atrium-project round 3). No version bump.

## 2026-11-09 — #10: text quality only; the quality set v2 (atrium-project#83)

* **Asked (K4TEL):** terms about a document's form and terms about its content are two groups, never mixed. This
  repository gets text only, page-classification images only. The schemes are to suit a historical documentary
  archive.
* **Found:** two of v1's factors asked a text-only model about the page: `f_mirrored` ("a mirrored or upside-down
  scan") and `f_handwriting` ("handwriting read as print"). The page's orientation and script are its form,
  page-classification's B4 and B3 answers from the image.
* **Written (not pushed):**
  * **`tools/decide_lines.py`:** the two become text symptoms, `f_inverted_letters` (letter shapes no word uses)
    and `f_script_misread` (nearly every letter wrong, word shapes kept); `RULE_VIEW` follows; `QUALITY_SCOPE`, written
    into the set as `scope`; the docstring.
  * **`decisions/line_quality.v2.json`** (digest `7bac738e…`), from `--write-question-sets`; v1 (`dc723b67…`, never
    run) deleted. `decisions/line_category.v1.json` is byte for byte unchanged.
  * **Tests:** `tests/test_decide_lines.py`, the renamed factor and a new test that the set asks about the text and
    never the page, with one quality set committed.
  * **Docs:** `docs/usage.md`, the factor list and a note on the page's form.
* **Checked:** the full suite, 2,396 passed, 13 skipped, 2 xfailed; ruff check and format.
* **Records:** `plans/10.plan.md`, `digests/10.digest.md`.
* Committed locally, not pushed; files delivered as per-repo archives.

## 2026-11-11 — The output contract: this repository's part of doc-schema-v2 (atrium-project, issue to be opened)

* **Asked (K4TEL):** the logs after the meeting of 11 November (ARÚP's output contract,
  [meeting digest](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/digests/project_state_1111.md)):
  this repository's slice of the consolidated schema issue, #10 and #4 refreshed, superseded statements marked. ATR's
  output is to be accepted as JSON with content blocks, read in the correct order and processed as usual text.
* **Decided in session:** plans only this round; the schema issue is not opened yet (placeholder name
  `doc-schema-v2`); page classification runs on every PDF and image, bundled with the ATR call; digital-convert's
  text-layer verdicts become a marker set of their own (`decode`, `decode_score`), and `categ` is this repository's
  only.
* **Found:**
  * no docproc reader exists; the generic JSON reader keeps no geometry and no order, and `TextPage` has no geometry;
  * ALTO TextLine boxes are read and dropped (`service/utils.py`); `pages[].ocr.engine` is run data (D9);
  * digital-convert's `Garbage`/`Inverted` lines are never re-scored (`DECODE_VERDICTS`, `document_hook.py:538`);
  * the page merge replaces every line of a `needs_ocr` page (`replace_page_rows()`, called at
    `document_hook.py:519`); D14 replaces only the lines that do not decode;
  * `source.sha256` and SHA-256 file entities; `cleaned_lines.json` named in the paradata although not stored;
  * `trimmed`/`skipped` limit notes and the `partial` batch status, which D13 turns into refusals; the 99999
    placeholder for a line that cannot be scored is `text_util.PPL_FAILED` (Q7).
* **Written here (not pushed):**
  * **`plans/doc-schema-v2.plan.md`:** new; the fields written here, seven tasks with their code (the docproc
    reader, the record from ATR, the D14 merge, every line scored, SHA-512, limits, run data), the paradata of both
    actions, what it depends on (hub tasks, Q1–Q5, Q7), the superseded statements (closed issues' files listed, not
    edited), what is parked.
  * **`plans/10.plan.md`, `digests/10.digest.md`:** parked during the pilot phase; Phase A's "proceeds" and the next
    step marked superseded; the existing content kept as the record.
  * **`plans/4.plan.md`, `digests/4.digest.md`:** still deferred; the licence-ranking note marked superseded (D2); a
    fine-tuned scorer would score born-digital lines too (D17).
  * **`DEVLOG.md`:** the header (open issues, the starting set of the pilot phase, the latest entry, stale since
    11-06) and this entry.
* **Not posted:** nothing on #4 or #10; the questions are in the hub plan's list (Q2–Q5, Q7).
* Plans only; no code changed. Files delivered as full files.

## 2026-11-12 — atrium-project#84: ocr-postprocess becomes the record builder; rules 1–8

* **Asked (K4TEL):** align the logs with ARÚP's output contract of 12 November (the .docx of that day, replacing the
  meeting document of 10 November) and with David Novák's comments of 11-12 (atrium-project#84 opened, #13, #16,
  #78); `test` fetched first (all seven working branches = `test`).
  Anchor: contract digest · [hub plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Decided in session:** the tool slices are named `plans/84.plan.md`; the translator keeps `amcr-fields.txt` as a
  documented example that nothing loads (no default list, D34); the hub's #84 plan carries a reply draft agreeing on
  points 1 and 2.
* **Found:**
  * the document passes the evaluated batch runs — `apply_page_perplexity_blend()` (`classify_TEXT.py:700`) and
    `apply_document_postprocessing()` (835) — are called only in the batch's `process_document()` (1166, 1173), not
    by the service or `record_scoring.py` (rule 4);
  * `record_scoring.py:144` and `document_hook.py:591` still skip `Garbage`/`Inverted` lines (rule 2);
  * `POSITIONAL_BLOCKS` (`document_hook.py:69`) includes `tables`, which leaves the record (D26).
* **Written here (not pushed):**
  * **`plans/84.plan.md`** (was `plans/doc-schema-v2.plan.md`, rewritten): the docproc reader, the record builder
    with H15's page check, the merge of two outputs (H6, D21), scoring rules 1–8, ALTO out of the pipeline path, the
    PCSS converter's owner as a hub question;
  * **`plans/4.plan.md`, `digests/4.digest.md`:** 11-12 sections: rule 8 freezes the scorer for the pilot;
  * **`DEVLOG.md`:** the header and this entry.
* **Not posted:** nothing on GitHub; questions stay on the hub's list for the next meeting.
* Plans only; no code changed. Files delivered as full files.

## 2026-11-13 — atrium-project#84 round 2: the record builder

* **Asked (K4TEL):** adapt the tool repositories to the hub side of doc-schema-v2, on the re-vendored shared
  modules; every new or edited file delivered, the vendored ones excepted. Decided: adapt plus the tasks that need
  no docproc answer from ARÚP; windows as `split`, prompt budgets as `sampled`, every other cut fails (D13).
* **Done (local branch, delivered as an archive):** the docproc reader and `build_record.py` / `POST /build_record` (one producer); every line scored; the origin guard and the OCR hand-off removed; D13 cuts fail; paradata 3.0.
* **Checked:** the full test suite; ruff; the regenerated spec; the local chain check (seed, docproc, build, nlp-enrich, YAKE, hub `e2e_assert.py --require-current-major`).
* **Detail and what is deferred:** `plans/doc-schema-v2.plan.md`, "Status — round 2". Hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Not posted; not pushed.**
* **Merged 11-14** as #11 (`3147c72`).

## 2026-11-13 — atrium-project#84 round 4: the push checked

* **Asked (K4TEL):** fetch the pushed branches and the comments since 12 November, and bring the logs up to them.
* **Found:** the push of 11-13 on `test` lacks `tests/fixtures/docproc/`, keeps `tests/test_ocr_handoff.py` and lacks the addendum's re-vendored shared files; and `.github/production-image.json` does not declare `build_record.py`, `docproc.py` and `score_record.py` (the hub's image-closure test). Fixed: 2324 pass.
* **Written here (not pushed):** `.github/production-image.json`; `plans/doc-schema-v2.plan.md` (the round-2 status, the push, atrium-digital-convert#9 points 1 and 4). This file: the round-2 entry of 11-13 and this one.
* **Detail:** `plans/doc-schema-v2.plan.md`, "Status — round 2"; hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Not posted; not pushed.**
* **Merged 11-14** as #11 (`3147c72`).

## 2026-11-14 — atrium-project#84 round 5: the PR's checks

* **Asked (K4TEL):** check the doc-schema-v2 PRs and fix their problems.
* **Found:** [atrium-ocr-postprocess#11](https://github.com/ufal/atrium-ocr-postprocess/pull/11) fails drift (the hub pin at `v1`) and api-contract (record major 1.0 → 2.0, no major version yet); build / test: `tests/fixtures/docproc/*.json` was not committed and `tests/test_ocr_handoff.py` (which imports `OCR_HANDOFF`, gone in 2.0) was still there; api-contract also reports `ocr_handoff` and `skipped_decode_verdict` gone.
* **Written here (not pushed):** the re-vendored `atrium_rocrate.py` and `tests/test_atrium_rocrate.py` (`#no-licence-asserted` on the crate root again), `tests/fixtures/docproc/*.json`, `tests/test_ocr_handoff.py` (removed); `plans/doc-schema-v2.plan.md`, "Status — PR".
* **Checked:** the full suite, 2325 passed.
* **Next:** the pin commit after the hub's PR merges; the major version at the release. Hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md), "Status — PRs".
* **Not posted; not pushed.**
* **Merged 11-14** as #11 (`3147c72`).

## 2026-11-14 (afternoon) — atrium-project#84 round 6: the rest of this repository's part

* **Asked (K4TEL):** complete the doc-schema-v2 update in every repository.
* **Done (local, not pushed):** `atrium_document.py`, its schema and `tests/test_document_originators.py` re-vendored: rows may carry `lines[].unit: "block"` (rule 5, written by ocr-postprocess only), and `quality_summary.lines` counts them as `block_units`. `v2.0.0-beta` as the unreleased version: `setup/para_config.txt`, `CITATION.cff`, `service/openapi.json` (re-exported) and a CONTRIBUTING.md row marked Unreleased; api-contract passes with it; Rule 4: `record_scoring.document_passes()` runs the batch's `apply_page_perplexity_blend()` and `apply_document_postprocessing()` (dedup, Trash islands, page context, inverted sweep) on the scored lines, in `build_record` and `/score_record`; `rot_ratio` is computed as the batch does. Answers without the model's signals pass through unchanged; Rule 5: `docproc.py` marks a block without lines and without a line break `unit: "block"`; `page_records_from_lines()` leaves such rows out of the page's score and band; No object sampling: `text_formats.py` (this repository owns it) judges a PDF page on all its objects; `PDF_OBJECT_CAP` and the `pdf_objects_capped` note gone (`tool_limits.py`, `service/text_inference.py`, `.env.example`, service README, `docs/text_inputs.md`, `tests/test_limits.py`); `tests/fixtures/docproc/*.json` again, to be added with `git add -f`: the push of 11-14 left them out a second time.
* **Checked:** the full suite, 2332 passed; the spec export; `compare` against the latest release: compatible at v2.0.0-beta.
* **Next:** the hub's second PR for #84, then the pins; then this PR. Hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md), "Status — round 6".
* **Not posted; not pushed.**
* **Merged 11-14** as #11 (`3147c72`).

## 2026-11-15 — atrium-digital-convert#9: the text-only inputs and the rendered office documents

* **Asked (K4TEL):** adapt the other repositories to digital-convert#9 (office documents as native text on rendered
  pages; TXT, CSV, TSV and JSON extracted as they are).
* **Done (local, not pushed):**
  * `docproc.py`: `DIGITAL_FORMATS` takes `txt`, `csv`, `tsv`, `json`, so those records are `origin: digital`
    (they were `atr`);
  * `tests/fixtures/docproc/rich.digital-convert.docproc.json` regenerated (3 rendered pages in pt);
    `sample-csv.digital-convert.docproc.json` added;
  * `tests/test_build_record.py`: the flow tests on the CSV, the office document's pt pages, the four formats.
* **Checked:** the full suite.
* **Detail:** `plans/doc-schema-v2.plan.md` (the #9 bullet); digital-convert's `plans/9.plan.md`.
* **Not posted; not pushed.**
* **Merged 11-15** as #12 (`c9064d1`).

## 2026-11-16 — atrium-project#84 round 7: the merge of a mixed document (H6)

* **Asked (K4TEL):** close the doc-schema-v2 gaps left at the `test` heads, against ARÚP's contract of 12 November.
* **Done (local, not pushed):**
  * `docproc_merge.py` (new): the ATR's docproc (stored) and digital-convert's (not stored) give one record. The text
    layer's exact lines stay on the pages that did not need the ATR, each linked to the ATR block that holds most of its
    box (else the nearest; a nested `.t0` wins over its figure); the ATR's lines fill the forced pages and the blocks no
    kept line falls into; the ATR's reading order (H8). It fails the job on swapped roles, other pages, forced pages
    other than digital-convert's, a page size beyond 2 pt or 1 % (D28), or a text-layer page the ATR has no block on;
  * `build_record.py` `--text-layer-docproc`, `/build_record` `text_layer_docproc`; the paradata name digital-convert's
    docproc as not stored (D23) and the forced pages as `atr_pages`; `origin` `digital` while a text-layer line is kept;
    a baseline's page rows must be pages of the original (page-classification may write first, H3);
  * `docproc.py`: per-block lines, `pixelRatio` → `canvas.pixel_ratio`, the ATR's `forced` echo, an unknown
    `coordinateUnit` refused; `/score_record` answers `ContentLimitError` with 422, not 500;
  * docs, `service/openapi.json`, the image and release-bundle lists, CONTRIBUTING's unreleased row.
* **Checked:** the full suite (2363 passed); the local chain with digital-convert and the hub's stand-in (below).
* **Detail:** `plans/doc-schema-v2.plan.md`, "Status — round 7"; hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Not posted; not pushed.**
* **Merged 11-16** as #13 (`3d62da8`).

## 2026-11-16 (night) — atrium-project#84 round 8: the meeting's follow-ups

* **Asked (K4TEL):** the follow-ups of #84 that the meeting decided and need no outside answer; per-repository archives.
* **Written here (not pushed):** `/process` and `/score_record` in the record's names (`line`, `categ`, `page_index`, `page`); docproc decode flags read in both spellings. 2364 passed.
* **Detail:** `plans/doc-schema-v2.plan.md`, "Status — the meeting's follow-ups"; hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md), "Status — round 8 (implemented)".
* **Not posted; not pushed.**
* **Merged 11-16** as #15 (`0c8867a`).

## 2026-11-19 — atrium-digital-convert#9: spreadsheets keep every cell

* **Asked:** motyc on atrium-digital-convert#9 (11-18): in AMČR's sheets the numbers and dates are the content, so every
  non-empty cell is kept as text, numbers and dates as the sheet displays them. K4TEL: digital-convert converts an XLSX or
  XLS to ODS with LibreOffice, in cs-CZ, and reads it with this repository's shared reader.
* **Done (local, not pushed):** `text_formats.py` `_ods_sheet_lines` keeps every non-empty cell, its paragraphs being the
  text the saving application displayed (`1,50`, `15.3.2021`, `PRAVDA`); a typed cell without them keeps its stored value,
  counted (`ods_values_as_stored=N`, not lossy). `read_xlsx` is unchanged (text cells; the text-lines path) and says why.
  Tests, `docs/text_inputs.md`, CONTRIBUTING's unreleased row.
* **Checked:** the full suite (2360 passed).
* **Next:** digital-convert re-vendors `text_formats.py` and pins this repository's merge commit.
* **Not posted; not pushed.**
* **Merged 11-19** as #16 (`fac15d4`).

## 2026-11-19 (round) — the threads since 16 November, Ronald's answers, the pilot dates

* **Asked (K4TEL):** the log round of 11-19: `test` heads, open issues' threads and the ARÚP issues they link.
* **Fetched:** `test` = `master` = `fac15d4` (#16 merged 11-19); the hub `a7e440b`, `v1` = `02cbd01`. No new comment
  on #4, #10 or #14.
* **Found:**
  * Ronald's answers (aiscr-docs-pipeline#17, 11-17) match the builder: derived line boxes (ask 7,
    `docproc.py:10-13,180`), `all_engines_failed` fails the task (ask 9, `docproc.py:176`).
  * Ask 10: the ATR's text-layer fast path still measures the MediaBox without `/Rotate` or `UserUnit`, so
    `_check_geometry` (`docproc_merge.py:86-104`) fails a mixed document with a rotated or cropped text page
    (`coordinate_mismatch`) until the open variant. Fail-fast as agreed; a pilot risk (hub Q25).
  * The open ATR's draft schema (aiscr-atr PR #5) has no block `id`, `cellGrid`, `continuedFrom`/`continuedTo`,
    `parentBlockId` or `readingOrderRole`: #14's tasks 1–2 wait for its list on aiscr-docs-pipeline#17.
  * `README.md:96` says page-classification sends pages to text recognition; digital-convert's verdict does (H3, H4):
    a later docs PR (atrium-project#84). `scheduled-smoke.yml` runs daily: dropped under the agreement of 11-12
    (atrium-project#40).
* **Written here:** `digests/14.digest.md`, `plans/14.plan.md`; `plans/doc-schema-v2.plan.md` ("Status — 11-19");
  the hub links `doc-schema-v2.*` → `84.*`; `Merged` lines on the entries of 11-13 to 11-19; this header. Removed:
  the pairs of #1, #2, #6 and #8 (closed; nothing outside the logs cites them).
* **Next:** #14's task 8 (docs) when K4TEL takes it; tasks 1–2 after aiscr-docs-pipeline#17; the release batch
  (atrium-project#77).
* Logs only; no code changed. Files delivered as full files.

## 2026-11-22 — atrium-project#79: documentation and CI triggers, merged as #17

* **Merged 11-22** as #17 (`a0509c1`), squash: this repository's documentation round for atrium-project#79 and the CI
  trigger change of atrium-project#40. Its last commit re-pinned the hub reusables to `fbffe25` (`v1`, the merge of
  atrium-project#93), so Workflow Policy Lint now refuses a branch push and a schedule outside `codeql` and
  `security`.
* **Checked after the merge:** the merged pull request's `docker.yml` run (its `closed` event) passed on the new
  reusable and published `:test` from the merge commit. `docs_check.py` and `runbook_check.py` pass on `test`.
* **Not yet in effect:** GitHub reads `schedule:` and `dependabot.yml` from the default branch, `master`, which still
  has the old workflows: `scheduled-smoke.yml` keep their schedules there, and Dependabot its version updates, until
  `test` is merged into it with the 2.0.0-beta release batch (atrium-project#77).
* **Follow-ups the PR left:** the committed `paradata/*.json` samples still carry licence fields; the comments of
  `setup/para_config.txt` describe a calculated licence floor; some `.env.example` limit comments are stale;
  `/process` does not report a lossy read.
* **Detail:** hub [plan of #79](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/79.plan.md),
  "Where it stands — 2026-11-22";
  [plan of #40](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/40.plan.md).
* Logs only; not pushed.

## 2026-11-24 → 2026-11-25 — v2.0.0-beta release prep (#18), the samples

* **PR #18** (`v2-beta-prep` → `test`, head `46e1ee1`): `CITATION.cff` dated 2026-11-26; the five June paradata
  removed; the follow-ups of #17 (`setup/para_config.txt`, `.env.example`, docs).
* **Samples** (`14f8a3b`, runner `ed86807`): `data_samples/RECORD/` holds the records built from the three docproc
  fixtures (the ATR's, digital-convert's, a mixed document), with their paradata in `data_samples/paradata/record/`;
  `data_samples/paradata/batch/` one batch pipeline run. The 8 older paradata of `87ce485` removed (`46e1ee1`).
* **Checked 11-25:** 9 of 9 paradata `completed`, every SHA-512 resolves; the three records are valid 2.0 and every
  line names a block of its docproc; the mixed record passes the hub's `e2e_assert.py --docproc`. CI green.
* **Open (v2.0.1):** `/process` answers 200 for a lossy read; a rotated or cropped mixed document fails until the
  ATR measures the displayed page.
* Logs only; not pushed.

## 2026-11-27 — atrium-project#84: the non-A options prepared (ARÚP's answers pending)

* **Keep-native (R4):** `docproc.OFFICE_FORMATS`; `docproc_merge.merge` runs `_text_layer_page(by_text=True)` on a forced page of an office text-layer docproc that has lines: an ATR block's own lines are dropped only when the native lines linked to it hold ≥ 50 % of its words (`KEEP_NATIVE_MIN_RECALL`), a table's whenever native cells were linked. `atr_page_missing` still fails such a page with no ATR block. PDFs unchanged. Six tests.
* **1b:** `name_only` in 13 batch CLIs (`page_split`, the stats scripts, `text_split`, the five extractors, `classify_TEXT`, `aggregate_STAT`, `score_record`); model ids with `local_only`. `tools/decide_lines.py` untouched (parked). A `page_split` test.
* **Checked:** 2367 passed (2360 at baseline); openapi regenerated (the record schema's H3 descriptions); the hub's lane replayed locally with `build_record.py --no-score`.
* **Shared:** the re-vendored `atrium_paradata.py` (`name_only`, `start --config-name`, `RENDERED_PDF_DISTRIBUTION`), `atrium_document.schema.json` (H3 descriptions: the forced pages and the pages showing graphics) and `atrium_rocrate.py` (a docstring), byte-identical to the hub's; the pin moves to the hub's squash commit before the PR opens.
* **Not in the PR:** the committed samples, regenerated from the merged code before the tags.
* The change is `atrium-ocr-postprocess.decisions-84.zip`, these logs `atrium-ocr-postprocess.agent_dev_logs.zip`.
* Logs only; not pushed.

## 2026-11-27 (evening) — atrium-project#84: ARÚP's answers, #19 adjusted

* **ARÚP (comment 7, motyc 16:25):** 1(c), 2(b), 3(b) pictures only (the PDF rule), 6(c) with `figure` blocks.
* **Decision 3:** keep-native reverted: `docproc_merge.merge()` takes the ATR's lines on every forced page, office or
  PDF; its six tests go.
* **Decision 6:** digital-convert's docproc now carries `figure` blocks with no lines and no `imageRef`; the reader
  already reads such a block as no lines. Tests cover a text-layer docproc and a mixed merge with figure blocks.
* **Decision 1:** the 13 batch command lines drop every folder and file key from `config` and name their inputs and
  outputs as entries (file name, SHA-512, `stored: false`); `classify_TEXT.py` and `aggregate_STAT.py` name the
  records they write. Models stay by name; the `ocr_engine` parameters of the GLM and LayoutReader extractors name
  a local model, never its path (G1 of 11-27, lost with the container and redone).
* **Not done here:** the batch sample (fastText's host is blocked in this container) is for the cluster.
* **Verified:** 2370 passed, 16 skipped, 2 xfailed; records built from digital-convert's docprocs with figure blocks,
  and both mixed documents, in the hub lane's local replay.
* Not pushed.

## 2026-11-28 — atrium-project#84: merged, v2.0.0-beta released

* **Merged:** #18 (release prep, `700846b`, 11-25) and #19 (`7eea714`, 11-28: ARÚP's answers, decisions 1, 3, 6),
  squash. Before the merge #19 was re-pinned to the hub's `ff0a8ea` (`v1`, atrium-project#95's merge; 10 references)
  and got its samples.
* **Released:** `v2.0.0-beta` on `6008e0c` (#19 plus `CITATION.cff` `date-released: 2026-11-28`), published 11:44 UTC,
  immutable, "Record Schema 2.0 update of `atrium_document`", the curated notes above the generated part. Release run
  46140643800 green: tests, smoke, build and push with Trivy, the CVE gate and the promotion to the scanned digest,
  the OpenAPI checks, the assets (`images.json`, `openapi.json`, `service_bundle.zip`). `master` = `test` = the tag;
  `CITATION.cff`, `service/openapi.json` and `setup/para_config.txt` say 2.0.0-beta.
* **Samples:** the three records and the batch run (five stage logs and the run summary) made again on the cluster;
  their 9 paradata name runner `b67f3ca`, #19's head before the sample commit, whose code is the tag's (reachable
  through the PR). All `completed`; `config` without paths or file names; files as entries by name and SHA-512.
* **#14:** the `figure` blocks it has to take are released in both repositories; the issue still waits for the open
  ATR's emit list (aiscr-docs-pipeline#17).
* **Not yet, in the hub:** both E2E lanes on the `2.0.0-beta` images; the chain sample (`fixtures/chain/CTX000000003`)
  re-run at this tag, since its paradata name #84's PR heads; `doc-schema-v2`'s tag, asked of motyc on
  atrium-project#84.
* Logs only; not pushed.

## 2026-11-28 (later) — atrium-project#84 / #10: one rule for both entry points (record 2.0, paradata 3.0)

* **Asked (K4TEL):** after the release, the command line and the service aligned once more on record 2.0 and
  paradata 3.0; `agent-skill` aligned with `test`.
* **Changed:**
  * A read that left content out fails the document on both sides (`content_lost`, D13): `text_split.py` used to
    write it as `partial`, the service passed all but two such reads as 200. The rule is
    `document_hook.CONTENT_LOSS_NOTES`, not `text_formats.py`, which atrium-digital-convert vendors by pin.
    Text that may only be altered (recovered XML, replaced characters) stays `partial`.
  * LayoutReader: out of memory fails the page in the batch, as it fails the call; asked for and not installed, the
    service answers 501 `dependency_missing` instead of the ALTO order under LayoutReader's name. The batch
    extractors record `parameters.reading_order`, as `/process` does.
  * `/process`: a record write it cannot attribute to a page (a multi-page ALTO, a JSON or text upload without
    `page` with a multi-page record) is refused, 422 `unattributable_pages` (a log warning and a 200 before); its
    paradata name the task type it ran, not `sniff`.
  * `score_record.py`: a `ContentLimitError` fails that record and the paradata are still written; `pages` is a
    parameter on both sides; the record read is named when nothing was written, as the service names it.
  * `/build_record`: a `RuntimeError` is a named 500 (`build_failed`), as the command line's failed paradata.
* **Tests:** a `build_record` parity test (three docprocs: the record byte-equal, inputs, outputs, parameters and
  config but the entry-point key); the stale out-of-memory parity test now pins the failure; `text_split`,
  `/process` and LayoutReader tests follow the rules. Full suite green; coverage 78.8 % (floor 61).
* **Left as is:** the service's `MAX_PAGES`/`MAX_LINES_PER_PAGE` bound one request's cost; the batch has none (a
  documented entry-point difference).
* **Pushed (11-29):** #20 (`v2-beta-post` → `test`) and #21 (`agent-skill-v2-beta` → `agent-skill`), with the hub's
  atrium-project#96 (atrium-project#84); #21 got a follow-up commit for the deletions the first one missed and
  ocr-postprocess's 12 sample files. The `gh-pages` card is deployed. CI: checks green on the first commits.

## 2026-11-29 — #10: the decision-model command line re-based on record 2.0 (atrium-project#83, parked)

* **Asked (K4TEL):** adapt the DM issue and command line to record 2.0 and paradata 3.0, with better JSON schemas for
  the answers; then align them with atrium-project#84's decisions (motyc, comment 7). Parked: nothing asked of ARÚP or
  ARÚB, nothing run.
* **Changed:**
  * `decisions/question_set.schema.json`, `decisions/answers.schema.json` (new), two examples,
    `tests/test_decision_schemas.py`; `line_quality.v2` and `line_category.v1` re-emitted, questions unchanged.
  * `tools/decide_lines.py --records`: records 2.0 beside the batch CSVs; a record's lines scored again as the record
    builder scored them (the service's FastText and perplexity model, `score_line`, the document passes for `pp_*`);
    block units not asked; drift counted. Answers per set keyed by the record's `page` and `line`, the subject with
    the original's file name and SHA-512 when the record has them; no run data. Fail-fast per document, `--resume`.
  * Paradata: `config` only what shaped the answers (on `--records` the perplexity model, `model_name`; `served_on`
    moved to the summary); every file by name and SHA-512; `parameters.selection`; `--sample-rate` a `sampled` note
    in `limits`; the sampling hash is SHA-512.
  * `docs/usage.md` and CONTRIBUTING's Unreleased row.
* **Tests:** 79 DM tests (`tests/test_decide_lines_records.py` new, with a stand-in for the two model-derived
  inputs); the suite (`-m "not slow" --cov`) 2393 passed, 15 skipped, coverage 79.0 % (floor 61); ruff 0.15.18 check
  and format clean; the sets regenerate unchanged.
* **Left as is:** `decision_client.py` (byte-identical); `categ` and `quality_score` rule-owned and frozen (D18).
* **Not pushed;** no release. The files and the rewritten issue body delivered for review.

## 2026-11-30 — #14 part 1; atrium-project#84 fail-fast and file names; #16, #67, #83, #14 (hub)

* **#14, part 1:** tables without `cellGrid` read from their HTML or pipe-table `content` (`_HtmlTable`,
  `_pipe_cells`, `_table_content_rows`, `_grid_rows`); `content.text` with a blank line between blocks and between
  pages (`build_record._content_text`); a block without an integer `readingOrder` fails the build by name; fixture
  `tests/fixtures/docproc/tables.atr.docproc.json`; reader docs in `service/README.md`, `docs/usage.md` and
  `docs/text_inputs.md`. Tasks 1–2 wait for the open ATR's emit list; #4 paused.
* **atrium-project#84:** `/build_record` 422 for a content limit and for a seed that fails the record schema;
  `/process` re-raises a content limit; `run_pipeline.py` exits 1 when a requested record is not written; four tests,
  each failing on the old code. `atrium_paradata.py` and `docs/reference/paradata.md`: file names
  `<run_id>-<8 hex>_<program>.json`.
* **atrium-project#16:** `.gitattributes` keeps `agent_dev_logs/` out of the release archives.
* **atrium-project#67 R7 / #83:** `.dockerignore` leaves `decision_client.py`, `decisions/` and `tools/` out of the image;
  `tools/ci/image_closure.py` clean.
* **atrium-project#14:** `.coveragerc` floor 70 (the test lane measured 78.84 % on 11-29).
* **Tests:** the suite (`-m "not slow" --cov`) 2419 passed, 16 skipped, coverage 78.69 % (floor 70); ruff clean on the
  changed files; `tools/docs_check.py` OK; the rebuilt `CTX000000001`–`3` records pass the hub's schema, positional and
  docproc-join checks.
* **Not pushed;** no release. Per-PR archives with their descriptions delivered.

## 2026-12-01 — #23 (`v2-beta-fix`): a record that cannot be built is refused

* `run_pipeline.py`: `--document-json`/`--document-json-out` with an input folder that does not hold exactly one file
  exits 2 before any stage runs. It ran every stage, skipped the record with a line on stderr and exited 0, a gap the
  D13 sweep found in the 11-30 fix. `tests/test_batch_integrity.py`: one test, failing on the old code.
* **Not pushed.**

## 2026-12-01 (A2) — #23: v2.0.1-beta

* Built on `db52684`, the re-pin commit that points the hub's reusables at `v1` = `8d0742d`
  (atrium-project#98).
* `CITATION.cff` 2.0.1-beta, `date-released` 2026-12-02 (the planned tag day); `setup/para_config.txt` `v2.0.1-beta`;
  `service/openapi.json` re-exported (`info.version` only).
* `CONTRIBUTING.md`: the Unreleased row is now v2.0.1-beta, with #14 part 1, the fail-fast fixes and this
  PR's smaller changes added.
* The sample records and paradata stay v2.0.0-beta's: rebuilding them needs the 1.18 GB fastText model,
  Qwen2.5-0.5B and torch, which this checkout lacks. `data_samples/README.md` and `docs/reference/paradata.md`
  say so, and what a run of this version changes (`content.text`'s blank line between blocks and pages, the
  paradata file name's `-<8 hex>`).
* **Checks:** the suite (`-m "not slow" --cov`) 2420 passed, 14 skipped, 2 xfailed, coverage 78.70 % (floor 70);
  `check_version.py --tag v2.0.1-beta --require-tag` OK; the hub's `workflow_lint.py` OK.
* **Not pushed.**

## 2026-12-02 — v2.0.1-beta, round 5: the batch fails as the service does

* **The 2.1.0 work folded into v2.0.1-beta** (decided 12-01): the D13 sweep's ocr-postprocess findings (2–6, 20–22,
  30; 7 was fixed in A1) and the run-summary name. Implemented by a delegated agent, reviewed here.
* **The batch path:** `document_hook.StageSkips` splits a resume (`skip(..., resume=True)`) from a failure; any other
  skip makes the stage `fail()` before `finalize()` and exit 1. Page split, the three statistics builders, the four
  extractors, classification and aggregation write nothing for a failed file, page or CSV, process the others, then
  fail; `run_pipeline.py` merges the failed stage's paradata, so the run summary says `failed`. A listed page without
  text raises; LayoutReader parses ALTO strictly; the batch perplexity refuses a line over the window or an unscorable
  line (`ContentLimitError`); aggregate reads with `on_bad_lines="error"` and exits 1 with no input; classification
  fails on any failed document. Strict reading is the only behaviour (`STRICT`, `--strict`, `--no-strict` gone).
* **Reader notes:** `xml_recovered`, `lone_surrogates_dropped` and `csv_unbalanced_quote` join `CONTENT_LOSS_NOTES`
  (fail, `/process` too; `decode_replacement` stays exempt); `NOT_READ_NOTES` (headers and footers, attachments,
  ignored bundle members, skipped notes, duplicate bundle formats, non-HTML EPUB spine items) become `sampled`
  `limits`, keyed by the note's name (no `/info` key exists for them).
* **Run summaries:** `<run_id>-<8 hex>_ocr-postprocess_pipeline-run.json`; `score_record.py` fails before it finalises.
* **Docs (here):** `docs/reference/licences.md` holds the component licences, moved from `paradata.md`; the README
  names LayoutReader among the models and the offline route; it links the licences page.
* **CI:** `max-skips: 9`; `security.yml` lost its duplicate `push: tags` and dead `release:` triggers.
* **Open:** a stage crash still leaves paradata `completed` (try/finally); the parked `tools/decide_lines.py` has the
  exit-1-with-completed pattern; "No pages to extract" exits 0; LayoutReader divides by zero on an empty CSV.
* **Checks:** the suite 2460 passed, 14 skipped, 2 xfailed, coverage 80.77 % (floor 70); ruff clean.
* **Not pushed.**

* `date-released` is 2026-12-03, the planned tag day (was 2026-12-02).
* **Galaxy (atrium-project#66):** `document_hook._baseline_is_invalid` checks a seed-shaped record that names
  `source.origin` (the batch's first stage writes it before any block) against the full schema; as a seed it
  failed, and every later stage downgraded its own output gate to a warning. Found replaying the line-quality
  wrapper's test; `tests/test_document_hook.py` pins it. Suite 2461 passed, 14 skipped, 2 xfailed, 80.77 %.

## 2026-12-03 — atrium-project#84, #16: a stage that stops says so; invented calibration text (`v2-beta-d13`)

* **The open items of round 5,** decided with the user on 12-02: only the extractors fail on an empty page list; the
  other stages keep exiting 0 when they have nothing to do.
* **A crashed stage:** each of the 12 stages ends its `try` with `except BaseException` →
  `document_hook.stage_crashed` (a `SystemExit` 0/None is a clean exit) before the `finally` finalizes. Work done
  before the logger existed moved inside the `try`: the folder listing (stats), the page list (extractors,
  classifier), GLM and LayoutReader loading, the classifier's model cache and GPU worker.
* **`PARADATA_DIR`:** the stages hard-coded `paradata/` while `run_pipeline._run_stage` watched `--paradata-dir`, so
  the pipeline merged none of them. `_run_stage` passes its folder as `PARADATA_DIR`;
  `document_hook.stage_paradata_dir()` reads it. Declared in `tests/env_contract_data.py` (batch only).
* **The run summary:** `merge_run_paradata` (canonical) derives the status from the stages' paradata, so an aborted
  run whose failing stage wrote none said `completed`. `run_pipeline` rewrites it `failed` with the reason in `error`.
* **Empty input:** `document_hook.no_pages_to_extract` fails the ALTO, JSON, TEXT, GLM and LayoutReader extractors
  (exit 1); GLM checks before loading the model; LayoutReader no longer divides by zero. The TEXT extractor skips a
  row without its file, page or path as a failed file (`stats.csv line N`) instead of `dropna`.
* **Invented calibration text:** the prose, stamp and caption rows of `tests/calibration_fixtures.py` replaced
  (25 phrases), each checked through `_rescore_row` at the swept bounds of the 7 constants with
  its route flags; the OCR garbage rows stay (`oueussd` keeps its strict xfail). The same phrases replaced in the
  tests, `docs/reference/categorization_rules.md`, `tools/gold/GOLD_CLEAR.csv` (regenerated, `--check` clean) and
  `tests/fixtures/quality_model_lines.csv`. `data_samples/test_alto_stats.csv` keeps the three sample documents;
  CTX200205348, A1739 and A679/2015 became synthetic ids. Left: the gold sidecars and `GOLD.md` (David's list), the
  `corpus_change.py` docstring id, `docs/issue30`, and `test_gold_objective`'s key into the real sidecar.
* **Tests:** `tests/test_stage_failures.py`, plus cases in `test_extract_text.py`, `test_extract_llm_alto.py` and
  `test_alto_text_preservation.py`; the 20 new tests fail on v2.0.1-beta.
* **Docs:** `usage.md` (Failures, Output, unreadable files), `reference/paradata.md`; the CONTRIBUTING row.
* **Not pushed.**

## 2026-12-04 — atrium-project#84, #16; #14: a line's language as ISO 639-1; two more fail-fast cases; docproc first

* **Asked (the user, 12-03):** close what the audit of the open issues found (atrium-project#67 as the umbrella).
* **Changed:**
  * `lang_codes.py` (new; 218 ISO 639-3 → ISO 639-1 codes, generated once from pycountry's table, no dependency) and
    `record_scoring.record_lang()`: the record's `lines[].lang` is `cs`, not `ces_Latn`, and absent for a language
    without a two-letter code (D8; the user's decision). The batch tables keep the label. Listed in
    `.github/production-image.json` and in `release.yml`'s bundle.
  * D13: `service/text_inference.py` fails the lines longer in bytes than the perplexity window when the tokenizer
    cannot count them (it returned quietly); `extract_TEXT_2_TXT.py` and `text_stats_create.py` fail the stage on an
    unreadable `pages_report.csv` (they went on without labels or with 0 illustrations).
  * #14: `service/README.md`'s first worked request is `/build_record` on a docproc (task 8);
    `tests/fixtures/docproc/columns.atr.docproc.json` (two columns, running headers and footers, out of order;
    valid against the ATR's schema) with two tests (task 6, the part that does not wait for Q24).
  * The vendored `atrium_limits.py` (the hub's new `sampled` wording); docs (README, `service/README.md`,
    `docs/reference/outputs.md`, `docs/usage.md`); the CONTRIBUTING `v2.0.2-beta` row.
* **Tests:** `tests/test_lang_codes.py`; cases in `test_limits.py`, `test_extract_text.py`,
  `test_text_stats_create.py`, `test_build_record.py`; record assertions now expect `cs`. The fast suite passes.
* **Not pushed.**

## 2026-12-04 — v2.0.2-beta prepared

* **Asked (the user, 12-04):** release notes for the tools ready to tag, and the version bump.
* **Merged before it:** #25 and #27 (the `v2-beta-d13` round and the audit round).
* **Changed:** `CITATION.cff` (`2.0.2-beta`, 2026-12-04), `setup/para_config.txt`, `service/openapi.json`
  re-exported (the version only). The CONTRIBUTING `v2.0.2-beta` row: the audit round's text had gone into the
  Status column; it now follows the d13 text in Highlights, and Status is empty, as for a released row.
* **Docs:** the README's quick start says 2.0.2-beta or later (its example shows `"lang": "cs"`) and what an older
  release gave; `data_samples/README.md` adds the change to what a newer run differs in. The committed records,
  made with v2.0.0-beta, keep fastText's labels: they are not made again here (no models).
* **Checks:** `check_version.py --tag v2.0.2-beta --require-tag` passes; the fast suite passes.
* **Not pushed.**

## 2026-12-06 — the research split: the quality model, the optimisation, the dataset tools, #30's switches and the decision-model tool leave `test`

* **Asked (the user, 12-04):** the default branches carry the production tool only; experimental code and docs
  live on a `research` branch in every tool repository (motyc on atrium-keyword-extract#2, `7411504181`; the user,
  `7411736657`).
* **Moved to `research`:**
  * the quality model (#4): `tools/quality_model/`, `setup/config_quality_model.txt`,
    `setup/requirements-finetune.txt`, six tests and their fixture, `KOREKTOR_URL`, the smoke lane's install;
  * the parameter optimisation (#3): `tools/const_importance_sweep.py`, `run_optim_pipeline.sh`,
    `importance_consensus.py`, `greedy_backward_elimination.py`, `run_ablation_study.py`, `ab_constant_eval.py`,
    `SWEEP_NOTES.md`, `RULE_COVERAGE.md`, `setup/requirements-sweep.txt`, three tests;
  * the dataset tools: `tools/build_annotation_sample.py`, `build_annotation_pack.py`, `project_annotation.py`,
    `build_token_lexicon.py`, `ocr_neighbours.py`, `tools/gold/`, three tests;
  * #30's reports and round: `tools/short_garbage_witness_report.py`, `tools/issue30_perplex_report.py`,
    `docs/issue30/`, one test;
  * the decision models (#10, atrium-project#83): `tools/decide_lines.py`, `decision_client.py`, `decisions/`, four
    tests with the parity pin, `DECISION_*`, the `decision_model` row, `docs/usage.md`'s section;
  * the GLM-4v method: `extract_LLM_ALTO_2_TXT.py`, `data_samples/PAGE_TXT_LLM/`, `run_pipeline.py`'s `glm`, the
    `LLM_*` keys, the `glm4v_9b` row, its test;
  * the research outputs: `data_samples/DOC_LINE_CATEG_gpt/`, `DOC_LINE_STATS_gpt/`, the two
    `*_page_stats_SHORT.csv`, `tools/page_stats_check.py`, `page_stats_rerun.sh`, their test.
* **The scorer:** #30's switches leave `text_util.py`, `classify_TEXT.py`, `record_scoring.py` and
  `setup/config.txt`: the shape witness and its floor (`SHORT_GARBAGE_WITNESS_*`), the token lexicon
  (`SHORT_GARBAGE_LEXICON_*`), `QUALITY_VOCABULARY_ENABLE`, `STRIP_SYMBOL_GLYPHS`, the page-relative perplexity blend
  (`PAGE_PPL_*`, the `perplex_blend` column) and `score_line`'s `apply_short_cap`. All shipped off. An A/B over
  18,075 lines (the samples' lines and the tests' strings, three signal settings each) gives the same 41 columns
  before and after; switched on in the old scorer, the witnesses change 164 categories and the blend 888, so the
  corpus reaches them. Six tests that only switched them on are gone; the rule-coverage,
  calibration, word-list, gold-objective and parity tests are rewritten on what stays (`DOMAIN_NOTATION_CATEG` is the
  one config-gated rule left).
* **Stays:** the scorer, the record builder, the service, `run_pipeline.py` (four methods), the calibration net, the
  offline re-scorer trio, `tools/make_tesseract_samples.py`, the decision record and the evaluation page (links to
  moved files point to `research`).
* **Shared:** the hub pin `0ba471d`; `atrium_document.schema.json`, `atrium_rocrate.py`, `tests/test_atrium_rocrate.py`
  re-vendored (atrium-project#104); `service/openapi.json` re-exported (the record's `additional_categories` and
  `additional_category_ids` only).
* **Docs:** README, usage, configuration, development, text inputs, the references (rules, outputs, licences), the
  service README, `data_samples/README.md`, the decision record and the evaluation page; CONTRIBUTING (the
  `research` row and section; the `v2.1.0-beta` row); plans 3, 4 and 10.
* **CI:** `max-skips` 9 → 3: the sweep-backend and decision-parity tests that skipped are gone.
* **Branch:** `research` exists (`8d8ff74`, the `v2.0.2-beta` head); after this pull request merges it takes fixes
  from `test` file by file, never by merge or rebase.
* **Not pushed.**

## 2026-12-06 — before 2.1.0-beta: the moved parts named with their links

* **Asked (the user, 12-06):** review `test`, `master` and `research` and close the gaps before 2.1.0-beta; `research`
  never tracks `test` and takes the files `test` updated by name at each tag release.
* **Found:** #29 merged as `997230f`, the tree of the prepared split; `research` (`0adc132`) synced from it by file,
  no file lost, no old pin. The README did not mention `research`; `data_samples/README.md` did not name the moved
  samples; the `v2.1.0-beta` row left out `data_samples/PAGE_TXT_LLM/`, the three `setup/*` files, `SWEEP_NOTES.md`
  and `RULE_COVERAGE.md`.
* **Docs:** the README's "On the `research` branch" section names every moved part with a link;
  `data_samples/README.md` names the moved samples; the `v2.1.0-beta` row is complete and links the branch;
  CONTRIBUTING's research section says how it is synced.
* **Logs:** Status lines in plans 4 and 10 and digests 3, 4 and 10; a note in `doc-schema-v2.plan.md` (the GLM-4v
  method is on `research`).
* **The sync at each tag:** the pull request carries this repository's script, rehearsed with this branch standing in
  for `v2.1.0-beta`.
* **Not pushed.**

## 2026-12-07 — #14: waiting for the open ATR's list

* **Decided (the user, 12-07):** tasks 1–2 of #14 wait for the open ATR's list of what it will not emit
  (aiscr-docs-pipeline#17); David Novák is not asked to chase it.
* **Logs:** a Status line in plan 14.
* **Not pushed.**

## 2026-12-09 — atrium-project#84 Q23: the job crate through the three operations

* **Asked (the user, 12-08/09):** every service operation that returns paradata takes and returns the hub's job
  crate (one block per service, merged into `paradata/<distribution>`).
* **Found (#33's checks):** the re-vendored modules read `ATRIUM_PARADATA_JOB` and `ATRIUM_PARADATA_JOB_ON_RERUN`,
  and `service/openapi.json` lacked the new reason code. So the env contract, the API contract and the docker smoke
  failed.
* **Done (not pushed):**
  * `/process`, `/build_record` and `/score_record` take `paradata_job` (a form part, read and checked before any
    model runs). Each returns it with the call's run in ocr-postprocess's block, every other block as sent.
    * A part that is not a job crate gets 422 `invalid_paradata_job`.
    * A re-run under `ATRIUM_PARADATA_JOB_ON_RERUN=fail` gets 409; the three operations declare it.
    * `service/openapi.json` is re-exported.
  * `.env.example` documents the two variables. A call never reads `ATRIUM_PARADATA_JOB` (hub fix: a run that
    writes no paradata file joins only a job crate it is given).
  * Docs:
    * `service/README.md`: the field, a "The job crate" section, the two errors and the setting;
    * `docs/reference/paradata.md`: the job crate, including that it holds one document;
    * the CONTRIBUTING `v2.1.0-beta` row.
* **Tests:** `tests/test_paradata_job.py`, 9 cases:
  * each operation's answer and the unchanged answer without the part;
  * the re-run policy (`replace`, then `fail` with 409);
  * a part that is not a job crate, refused before the classifier runs;
  * a service started with the variable, which writes no job crate.
  * The fast lane gives 1898 passed, 3 skipped.
* **Found, fixed in the hub:** a re-run was keyed on the config's script or keys, so `build_record.py` (`command`)
  and `/build_record` (`endpoint`) on the same inputs were two steps. A job crate holding both failed the merge
  (a version written twice). The hub's follow-up keys a re-run on the record type and the inputs alone.
* **Not pushed;** the pins move after the hub merges.
