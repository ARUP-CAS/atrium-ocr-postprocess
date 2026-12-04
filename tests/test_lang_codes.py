"""A line's language in the record is ISO 639-1 (atrium-project#84, D8).

The classifier answers fastText's label (`ces_Latn`); `record_scoring.record_lang()` states it as the
two-letter code the record schema names, and leaves `lang` out for a language without one.
"""

import pytest

from lang_codes import ISO1_CODES, ISO3_TO_ISO1, to_iso1
from record_scoring import NO_LANG, record_lang


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("ces_Latn", "cs"),
        ("__label__ces_Latn", "cs"),
        ("slk_Latn", "sk"),
        ("deu_Latn", "de"),
        ("eng", "en"),
        ("zho_Hans", "zh"),
        ("zho_Hant", "zh"),
        # Individual languages of a macrolanguage with a two-letter code (fastText's NLLB labels).
        ("arb_Arab", "ar"),
        ("lvs_Latn", "lv"),
        ("ekk_Latn", "et"),
        ("zsm_Latn", "ms"),
        ("pes_Arab", "fa"),
        # Already ISO 639-1.
        ("cs", "cs"),
        ("CS", "cs"),
    ],
)
def test_a_label_maps_to_its_iso_639_1_code(label, expected):
    assert to_iso1(label) == expected


@pytest.mark.parametrize("label", ["hsb_Latn", "szl_Latn", "yue_Hant", "", None, NO_LANG, "xx_Latn"])
def test_a_language_without_a_two_letter_code_gets_none(label):
    assert to_iso1(label) is None


def test_the_table_holds_only_iso_639_1_values():
    assert all(len(code) == 3 and code.isalpha() and code.islower() for code in ISO3_TO_ISO1)
    assert all(len(code) == 2 and code.isalpha() and code.islower() for code in ISO1_CODES)


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        ({"lang": "ces_Latn"}, "cs"),
        ({"lang": "ces"}, "cs"),
        ({"lang": "hsb_Latn"}, None),
        ({"lang": NO_LANG}, None),
        ({}, None),
    ],
)
def test_record_lang_states_iso_639_1_or_nothing(entry, expected):
    assert record_lang(entry) == expected
