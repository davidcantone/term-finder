"""Unit tests for text normalization, matching rules, line mapping, and snippets."""

from __future__ import annotations

from pathlib import Path

from term_finder.text_utils import (
    clean_text_block,
    clean_text_with_line_map,
    compile_terms,
    extract_context_snippet,
    find_matches_in_text_block,
    load_terms_file,
    parse_terms_text,
)


def test_case_and_accent_insensitive_matching() -> None:
    text = (
        "Under Artículo 15 of the LEASE, the applicant's résumé "
        "includes an indemnification clause."
    )
    compiled = compile_terms(["articulo 15", "lease", "resume", "indemnification"])
    matches = find_matches_in_text_block(text, compiled)
    assert [m[0] for m in matches] == ["articulo 15", "lease", "resume", "indemnification"]


def test_hyphenated_line_breaks_and_multiline_phrases() -> None:
    raw = (
        "The parties enter this commercial\r\n"
        "lease agreement. Standard indemni-\n"
        "fication and force\n"
        "majeure rules apply."
    )
    cleaned = clean_text_block(raw)
    assert "indemnification" in cleaned

    compiled = compile_terms(
        ["commercial lease agreement", "indemnification", "force majeure"]
    )
    matches = find_matches_in_text_block(raw, compiled)
    assert [m[0] for m in matches] == [
        "commercial lease agreement",
        "indemnification",
        "force majeure",
    ]


def test_clean_text_with_line_map_tracks_exact_lines() -> None:
    raw = "Line one.\nSecond line has commercial\nlease agreement.\nLine four indemni-\nfication."
    clean, lines = clean_text_with_line_map(raw)
    idx_comm = clean.index("commercial lease agreement")
    idx_indem = clean.index("indemnification")
    assert lines[idx_comm] == 2
    assert lines[idx_indem] == 4


def test_ligature_matching() -> None:
    raw = "The ofﬁce reviewed the ﬁling."
    compiled = compile_terms(["office", "filing"])
    matches = find_matches_in_text_block(raw, compiled)
    assert [m[0] for m in matches] == ["office", "filing"]


def test_whole_word_option() -> None:
    raw = "Review art. 15, article 20, and partial text."
    partial = find_matches_in_text_block(raw, compile_terms(["art"], whole_word=False))
    whole = find_matches_in_text_block(raw, compile_terms(["art"], whole_word=True))
    assert len(partial) == 3
    assert len(whole) == 1


def test_context_snippet_extracts_sentence() -> None:
    text = (
        "First unrelated sentence. "
        "Second sentence mentions indemnification clearly. "
        "Third sentence follows."
    )
    idx = text.index("indemnification")
    snippet = extract_context_snippet(text, idx, idx + len("indemnification"))
    assert snippet == "Second sentence mentions indemnification clearly."


def test_load_terms_file_cp1252_and_crlf(tmp_path: Path) -> None:
    terms_file = tmp_path / "windows_terms.txt"
    content = "artículo 15\r\n\r\nrésumé\r\nARTÍCULO 15\r\nforce majeure\r\n"
    terms_file.write_bytes(content.encode("cp1252"))

    terms = load_terms_file(terms_file)
    assert terms == ["artículo 15", "résumé", "force majeure"]


def test_parse_terms_deduplicates_and_trims() -> None:
    raw = "  lease \n\n  Lease \n force   majeure \n"
    assert parse_terms_text(raw) == ["lease", "force majeure"]
