"""The local Bible file reader (FR-027, adr-037); the CSV here is invented, never real verse text."""

import shutil
import subprocess
from pathlib import Path

import pytest

from bible_ontology.bible_text import USFM, BibleTextError, cite, load_bible
from bible_ontology.passage import ontology_books

HEADER = '"Verse ID","Book Name","Book Number",Chapter,Verse,Text'
CSV = f"""Invented Title (0000)


NOTICE: invented notice line, nothing real

{HEADER}
1,Alpha,1,1,1,"one, with a comma"
2,Alpha,1,1,2,"say ""hi"" there"
3,Alpha,1,1,3,third
4,Alpha,1,2,1,fourth
5,Beta,43,3,16,fifth
6,Beta,43,3,17,sixth
"""


@pytest.fixture
def csv_path(tmp_path: Path) -> Path:
    path = tmp_path / "invented.csv"
    path.write_text(CSV, encoding="utf-8")
    return path


def test_rows_load_and_verse_returns_text(csv_path):
    bible = load_bible(csv_path)
    assert bible.verse(1_001_001) == "one, with a comma"
    assert bible.verse(43_003_016) == "fifth"
    assert bible.verse(2_001_001) is None


def test_quote_and_comma_survive(csv_path):
    assert load_bible(csv_path).verse(1_001_002) == 'say "hi" there'


def test_title_and_notice_lines_are_skipped(csv_path):
    bible = load_bible(csv_path)
    assert len(bible.range(0, 99_999_999, limit=100)) == 6


def test_range_cuts_at_limit_and_truncated_says_so(csv_path):
    bible = load_bible(csv_path)
    assert [o for o, _ in bible.range(1_001_001, 1_002_001, limit=2)] == [1_001_001, 1_001_002]
    assert bible.truncated(1_001_001, 1_002_001, 2)
    assert not bible.truncated(1_001_001, 1_002_001, 4)
    assert [t for _, t in bible.range(43_003_016, 43_003_017)] == ["fifth", "sixth"]


def test_book_name(csv_path):
    bible = load_bible(csv_path)
    assert bible.book_name(43) == "Beta"
    assert bible.book_name(66) == ""


def test_missing_file_and_missing_header_raise(tmp_path):
    with pytest.raises(BibleTextError, match="absent.csv"):
        load_bible(tmp_path / "absent.csv")
    bad = tmp_path / "nohead.csv"
    bad.write_text("title\n\n1,A,1,1,1,x\n", encoding="utf-8")
    with pytest.raises(BibleTextError, match="nohead.csv"):
        load_bible(bad)


def test_row_outside_the_66_books_raises(tmp_path):
    bad = tmp_path / "range.csv"
    bad.write_text(f"{HEADER}\n1,A,67,1,1,x\n", encoding="utf-8")
    with pytest.raises(BibleTextError, match="range.csv"):
        load_bible(bad)


def test_cite_uses_usfm_codes():
    assert cite(1_001_001) == "GEN 1:1"
    assert cite(43_003_016) == "JHN 3:16"


def test_book_table_equals_the_ontology():
    books = ontology_books()
    assert USFM == {books.by_usfm(code).order: code for code in USFM.values()}
    assert len(USFM) == len(books) == 66


def test_bible_folder_is_git_ignored():
    root = Path(__file__).parents[1]
    if shutil.which("git") is None or not (root / ".git").exists():
        pytest.skip("no git repository")
    result = subprocess.run(["git", "check-ignore", "bible/rvg_2004.csv"], cwd=root, capture_output=True, check=False)
    assert result.returncode == 0


def _write(tmp_path: Path, body: str, name: str = "bad.csv") -> Path:
    path = tmp_path / name
    path.write_text(f"{HEADER}\n{body}\n", encoding="utf-8")
    return path


def test_bom_file_loads(tmp_path):
    path = tmp_path / "bom.csv"
    path.write_text(CSV, encoding="utf-8-sig")
    assert load_bible(path).verse(1_001_001) == "one, with a comma"


@pytest.mark.parametrize("row", ["1,A,1,1,1", "1,A,1,1,1,x,y", "1,A,one,1,1,x", "1,A,1,1,two,x"])
def test_malformed_rows_raise(tmp_path, row):
    with pytest.raises(BibleTextError, match="line 2"):
        load_bible(_write(tmp_path, row))


@pytest.mark.parametrize("row", ["1,A,1,0,1,x", "1,A,1,1000,1,x", "1,A,1,1,0,x", "1,A,1,1,1000,x"])
def test_chapter_or_verse_outside_1_to_999_raises(tmp_path, row):
    with pytest.raises(BibleTextError, match="line 2"):
        load_bible(_write(tmp_path, row))


def test_duplicate_verse_raises_naming_the_line(tmp_path):
    with pytest.raises(BibleTextError, match="line 3"):
        load_bible(_write(tmp_path, "1,A,1,1,1,x\n2,A,1,1,1,y"))


def test_limit_must_be_positive(csv_path):
    bible = load_bible(csv_path)
    for call in (bible.range, bible.truncated):
        with pytest.raises(BibleTextError, match="limit"):
            call(1_001_001, 1_002_001, 0)


def test_cite_unknown_book_raises():
    with pytest.raises(BibleTextError, match="67"):
        cite(67_001_001)
