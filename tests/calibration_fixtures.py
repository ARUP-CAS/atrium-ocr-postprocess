"""
calibration_fixtures.py
=======================
Fixtures for the #3 categorisation suite. The prose, stamp and caption lines are invented
(atrium-project#16): each stands in for a line of a typed report or a handwritten page and is
scored into the same category, through the same route, at the swept bounds of the tuning
constants (tests/test_rotation_regression.py). The garbage lines are OCR output without words.

Each fixture is (text, frozen_ppl, frozen_orig_lang_score, expected_categ, note).
`ppl` and `lang_score` are the values the GPU/FastText stage produced for the line
each fixture stands in for, so a test can feed them straight into the
pre_filter -> compute_quality_score -> categorize_line path WITHOUT any model,
exactly like tests/test_smoke.py::_process_mocked_line.

Ground-truth labels are deliberately conservative: only lines whose correct
category is not in reasonable dispute are included. Borderline 0.88-0.90 lines
(genuine "could be Clear or Noisy") are intentionally excluded so the suite
never encodes a coin-flip as truth.
"""

import pytest

# ── CLEAR: clean, confident Czech prose. Regression guard against demotion. ──
CLEAR = [
    ("na okraji vesnice.", 119.50, 1.0000, "Clear", "short clean Czech with a trailing period"),
    ("dějin středověkých", 15.88, 0.9136, "Clear", "two-word clean Czech, low ppl"),
    (
        "Díky ochotě majitele pozemku jsme mohli již roku 1924 na",
        60.00,
        1.0000,
        "Clear",
        "long clean prose with an embedded year (no LDL false-trigger)",
    ),
    (
        "Neohlášené nebo pozdě ohlášené nálezy se trestají pokutou",
        153.00,
        1.0000,
        "Clear",
        "long clean prose, rot_ratio 0.58 — must NOT be rot-penalised",
    ),
    (
        "svým názvem, nýbrž i místní pověstí,která praví,že na tomto návrší stávala",
        26.62,
        1.0000,
        "Clear",
        "clean prose dense in short function words (valid_ratio guard)",
    ),
    # (#3 Problem 2) clean Czech stranded at Noisy/0.8499 by the valid_ratio cap;
    # recovered to Clear via the LM-confident upright-Czech Clear-band bypass.
    (
        "í způsobilost k hlášení nebyla",
        66.00,
        1.0000,
        "Clear",
        "(#3 P2) raw QS >= 0.85, ppl 66, valid_ratio < 0.85 — LM bypass recovers Clear",
    ),
    (
        "Dovolujeme si oznámiti, že jsme koncem května t.r,",
        79.50,
        1.0000,
        "Clear",
        "(#3 P2) ppl 79.5, fragments (t.r) under-count valid_ratio — LM bypass recovers",
    ),
    (
        "li stáří sídliště sporné.",
        58.00,
        0.9999,
        "Clear",
        "(#3 P2) leading OCR fragment 'li' under-counts valid_ratio; low ppl recovers",
    ),
    (
        "ěřenim až do 4 dnů.",
        123.00,
        0.9988,
        "Clear",
        "(#3 P2) leading fragment 'ěřenim' + number; ppl < 180 recovers Clear",
    ),
]

# ── NOISY: readable but degraded; must stay usable, never Clear, never Trash. ─
NOISY = [
    (
        "Maždý nálezce movitých věcí jest povinný až do",
        268.00,
        0.6481,
        "Noisy",
        "leading typo Maždy<-Každy lowers valid_ratio just under Clear",
    ),
    (
        "Pončeni o povinnosti ku hlášení nálezu.",
        304.00,
        0.8557,
        "Noisy",
        "structurally clean despite Poučení->Pončeni typo; no-lexicon validator reads Clear "
        "(known limitation — would need a dictionary to demote)",
    ),
    (
        "kůlo jamkové.",
        223.00,
        0.9191,
        "Noisy",
        "short readable Czech; expected Noisy on the trailing '.' + 2-word fragment",
    ),
    ("dvorů v Kolíně.", 644.00, 1.0000, "Noisy", "3-word clean fragment, must not be Trashed by short/rot penalties"),
]

# ── TRASH (handwriting garbage): word-like random letters + high ppl. ────────
TRASH_GARBAGE = [
    (
        "C LaN-n 0(/r\u201c (A 30 Gx A 25 so pgAuc4pi) dato md3\u00f3ny",
        1064.00,
        0.3385,
        "Trash",
        "uncertain lang + high ppl, word-like blobs",
    ),
    (
        "kioum Lly ad luo a/l6 707 (woln.",
        1000.00,
        0.4715,
        "Trash",
        "structurally word-like garbage that currently scores Noisy 0.61",
    ),
    (
        "go04 344* Au\u00fd- Nudky oi oiti 0dCla. AKog,ndg\u00e9 Pe* 63 /\u0161bo0d",
        1032.00,
        0.2033,
        "Trash",
        "uncertain lang + high ppl",
    ),
    (
        "' ' \" k4\u017ee /olonbka,\"3 Ege 94%",
        1648.00,
        0.2013,
        "Trash",
        "uncertain lang + high ppl, currently Noisy 0.50",
    ),
    # (#3 Problem 3) confident-labelled garbage the lang-gated hard sweep misses
    # (slk @ 0.6658 >= HARD_SWEEP_LANG_MAX); the extreme-ppl route catches it. The corpus label
    # was `slk`; the fixtures are scored as `ces_Latn` (trust tier x1.0, production's x0.85) --
    # see test_fixture_languages_reach_the_guards_through_the_trust_tier.
    (
        "Alyrý cvod nede % Agrgr oAOrt",
        15168.00,
        0.6658,
        "Trash",
        "(#3 P3) extreme ppl 15168, slk:0.6658 — extreme-ppl route -> Trash",
    ),
]

# ── TRASH (inverted / 180-rotated scan): upside-down Czech. ──────────────────
TRASH_INVERTED = [
    (
        "noywqued noqnsoa es yasoq yuasvyo quqpzodo oqou onuauodo",
        856.00,
        0.7500,
        "Trash",
        "inverted prose, remap-capped lang 0.75 — sweep must catch via orig/diacritics",
    ),
    ('nupoy yoysqu A n7o. ouPpze" yuAoxw gsouutod nxyaya', 1928.00, 0.2245, "Trash", "inverted prose, uncertain lang"),
    pytest.param(
        "oueussd",
        850.00,
        0.9163,
        "Trash",
        "single inverted token, rot_ratio 1.0",
        marks=pytest.mark.xfail(
            strict=True,
            reason=(
                "issue #30: gating rule_short_garbage behind _has_strong_garbage_evidence() "
                "lets this reach Clear. Trash remains the CORRECT answer -- accepted technical "
                "debt, not a re-baselined expectation. strict=True so it goes red when fixed."
            ),
        ),
    ),
]

# ── SHORT DIACRITIC-FREE LINES: the population issue #30 is about. ──────────
#
# Every fixture above this point carries Czech diacritics, so the suite was
# structurally blind to the lines `rule_short_garbage` actually fires on:
# 1-3 tokens, no diacritics, weak language ID. A reviewer reported the gap
# (issue #30) and offered three candidates. Scored the way PRODUCTION scores
# them, all three are Trash on current `test` — the "green on master, therefore
# non-discriminating" reading came from `_categ`/`_process_mocked_line`
# hardcoding `original_lang="ces_Latn"`, which hands them trust tier 1.0 where
# production applies TRUST_TIER_UNKNOWN (0.50):
#
#   fixture           FastText      trust score   harness said   production
#   malakofauna       isl @ 0.56    0.2800        Trash          Trash
#   Equus caballus    ast @ 0.77    0.3850        Clear          Trash
#   diapozitiv        ron @ 0.97    0.4850        Clear          Trash
#
# So each entry carries its own `original_lang`. These are recorded as the
# CURRENT behaviour, not as a claim that Trash is correct for them — the
# opposite is the open question in #30. Freezing today's answer is what makes a
# change to it visible in review instead of silent.
#
# Updated by the `rule_short_garbage` evidence gate (#30): all three now reach
# `Clear`. That flip IS the change under discussion, recorded here as a diff
# rather than left as a claim. It is a trade, not a free win — the same gate
# also lets `oueussd` through, which is why the fixture below is a strict xfail.
VOCABULARY_SHORT = [
    ("malakofauna", 1210.00, 0.5600, "isl_Latn", "Clear", "(#30) domain vocabulary, FastText guesses Icelandic"),
    ("Equus caballus", 640.00, 0.7700, "ast_Latn", "Clear", "(#30) Latin binomial, FastText guesses Asturian"),
    ("diapozitiv", 900.00, 0.9700, "ron_Latn", "Clear", "(#30) Czech loanword, FastText guesses Romanian"),
]

# ── DOMAIN NOTATION: recovered by `is_domain_notation()` (rule_domain_notation).
#
# The half of the population that IS separable by shape. Unlike the vocabulary
# above, these have a form a regex can recognise, and the predicate added in
# `8fadeb9` keeps them out of `rule_short_garbage`. Pinned so that a change to
# the predicate has to be argued for rather than merely committed.
NOTATION_SHORT = [
    ("II/C", 6.0e7, 0.4000, "ces_Latn", "Clear", "(#30) grid reference, extreme perplexity, exempt from ppl routes"),
    ("Reg.Bez.Aussig.", 3400.00, 0.6100, "deu_Latn", "Clear", "(#30) German administrative abbreviation chain"),
    ("1 ks", 5.0e6, 0.5000, "ces_Latn", "Clear", "(#30) count with a multi-character unit"),
]

# ── NON-TEXT: numeric / code / stamp content. ───────────────────────────────
NON_TEXT = [
    ("\u010d: 4127 /1931.", None, None, "Non-text", "file-number stamp"),
    ("517.", None, None, "Non-text", "bare numeral + period"),
    ("3816/4%", None, None, "Non-text", "stamp-like ratio pattern"),
    ("P. T. Pan", None, None, "Non-text", "spaced-initials salutation, no real prose"),
]

# ── REGRESSION GUARDS: clean high-rot Czech that the rot penalty must spare. ─
ROT_FALSE_POSITIVE_GUARDS = [
    (
        "en\u00ed - hl\u00e1s\u00ed so \u00fa\u0159adu p\u00edsemn\u00e9",
        624.00,
        0.6824,
        "Noisy",
        "rot 0.55, weird 0 — currently Trash 0.45, MUST recover to >= Noisy",
    ),
    (
        "Sm\u011brem sev.v\u00fdch.od h\u00e1jovny pod vrchem,2 hod.cesty - lesn\u00ed",
        644.00,
        1.0000,
        "Noisy",
        "rot 0.64, fully readable — must not be depressed",
    ),
    (
        "spousty \u00falomk\u016f z m\u00eds, popel zuhelnat\u011bl\u00fd a drobn\u00e9 kost\u011bnn\u00e9 ozdobky.M\u00edsy J soux",
        203.00,
        1.0000,
        "Noisy",
        "rot 0.63, readable prose",
    ),
]

# ── HEADLINE_NUMBERED: short numbered headlines/captions, invented in    ──
# ── the shape of the lines of the 2026-07-02 review. ─────────────────────
HEADLINE_NUMBERED = [
    (
        "3, Popis lokality i - 4",
        268.00,
        0.9790,
        "Noisy",
        "(#3) numbered caption — forgiven-headline floor rescues it from Trash",
    ),
    (
        "6. Prameny 7",
        334.00,
        0.3869,
        "Noisy",
        "(#3) numbered TOC heading — forgiven-headline floor rescues it from Trash",
    ),
    (
        "8, Fotografie 1 - 3",
        153.00,
        0.6903,
        "Noisy",
        "(#3) numbered caption — forgiven-headline floor rescues it from Trash",
    ),
    (
        "Řez č. 2",
        82.00,
        1.0000,
        "Noisy",
        "(#3) numbered caption with abbreviation — forgiven-headline floor",
    ),
]

# ── SHORT_EXCEPTIONS: bare domain abbreviations/units, 2026-07-02 review. ─
SHORT_EXCEPTIONS = [
    ("mm", 900.0, 0.50, "Noisy", "(#3) bare unit — forgiven-headline floor escapes the <4-chars gate"),
    ("cm", 900.0, 0.50, "Noisy", "(#3) bare unit — forgiven-headline floor escapes the <4-chars gate"),
    ("Tb.", 900.0, 0.50, "Noisy", "(#3) bare abbreviation — forgiven-headline floor"),
    (
        "č.neg.",
        900.0,
        0.50,
        "Clear",
        "(#3) bare abbreviation — already escapes via the literal METADATA_MARKERS "
        "entry and its high valid_word_ratio lands it Clear, not just Noisy",
    ),
    ("č, neg.", 900.0, 0.50, "Noisy", "(#3) spaced/comma abbreviation variant — forgiven-headline floor"),
]

# ── ALLCAPS_HEADLINE: single all-caps vowel-bearing word, 2026-07-02. ─────
ALLCAPS_HEADLINE = [
    ("LITERATURA", None, None, "Process", "(#3) all-caps headline word — scored, not hard-routed Non-text"),
    (
        "ARCHEOLOGIE",
        None,
        None,
        "Process",
        "(#3) all-caps headline word — scored, not hard-routed Non-text",
    ),
]

# ── No ALL_FIXTURES aggregate. Deliberate; do not re-add. ────────────────────
# There used to be one here, concatenating the nine 5-tuple lists above. It was
# imported by nothing, and its deadness was the only thing keeping it harmless:
# rows in these lists may be `pytest.param(...)` wrappers rather than plain
# tuples (issue #30 marks one row of TRASH_INVERTED as a strict xfail), and a
# ParameterSet is a 3-field NamedTuple. So `len(row)` on a wrapped row is 3, not
# 5, and any consumer unpacking the aggregate positionally would raise a
# TypeError naming neither the list nor the row.
#
# Consume the individual lists instead. Anything reading one positionally
# outside a @pytest.mark.parametrize should go through
# tests/test_calibration.py::_row_values, which unwraps a ParameterSet; the
# arities are pinned by test_every_fixture_row_has_its_declared_arity.
