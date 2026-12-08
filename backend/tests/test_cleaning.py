"""Text cleaning: the rules every parser uses before text is stored."""

import pytest

from app.ingestion.cleaning import (
    is_page_number,
    line_key,
    normalize_text,
    repeated_lines,
    unwrap_lines,
)


def test_ligatures_and_wide_characters_become_plain_letters() -> None:
    assert normalize_text("ﬁnal ｏｆｆｉｃｅ") == "final office"


def test_invisible_and_control_characters_are_removed() -> None:
    assert normalize_text("in\u00advis\u200bible\ufeff text\x00\x07") == "invisible text"


def test_spaces_are_collapsed_and_lines_trimmed() -> None:
    assert (
        normalize_text("  many    spaces \t here  \n  next line ") == "many spaces here\nnext line"
    )


def test_windows_line_endings_become_newlines() -> None:
    assert normalize_text("one\r\ntwo\rthree") == "one\ntwo\nthree"


def test_at_most_one_blank_line_is_kept() -> None:
    assert normalize_text("first\n\n\n\n\nsecond") == "first\n\nsecond"


def test_words_split_at_the_end_of_a_line_are_joined() -> None:
    assert normalize_text("docu-\nments and infor-\n  mation") == "documents and information"


def test_hyphens_before_a_capital_letter_or_number_are_kept() -> None:
    # "Anglo-\nSaxon" and "COVID-\n19" are real hyphenated words, not split words.
    assert normalize_text("Anglo-\nSaxon") == "Anglo-\nSaxon"
    assert normalize_text("COVID-\n19") == "COVID-\n19"


def test_unwrap_joins_the_lines_of_a_paragraph() -> None:
    assert unwrap_lines("one line\nand the next\n\nand more") == "one line and the next and more"


@pytest.mark.parametrize("line", ["7", "- 7 -", "Page 7", "page 7 of 20", "7 / 20", "— 12 —"])
def test_page_numbers_are_recognised(line: str) -> None:
    assert is_page_number(line)


@pytest.mark.parametrize("line", ["Chapter 7", "7 reasons to read", "2026 Annual Report"])
def test_text_with_numbers_is_not_a_page_number(line: str) -> None:
    assert not is_page_number(line)


def test_lines_on_most_pages_are_repeated_even_with_different_numbers() -> None:
    pages = [[f"ACME Report - page {n}", f"unique line {n}x{n}"] for n in range(1, 5)]
    pages[1].append("only here")

    repeated = repeated_lines(pages)

    assert line_key("ACME Report - page 9") in repeated
    assert line_key("only here") not in repeated


def test_short_documents_have_no_repeated_lines() -> None:
    # With one or two pages, a repeated line is just as likely to be real content.
    assert repeated_lines([["Title"], ["Title"]]) == set()
