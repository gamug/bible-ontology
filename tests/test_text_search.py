"""Text search over the Bible file (FR-027, adr-038); every sentence here is invented."""

from pathlib import Path

import pytest

from bible_ontology.bible_text import Bible, load_bible
from bible_ontology.text_search import expand_query, normalise, number_words, search_text

HEADER = '"Verse ID","Book Name","Book Number",Chapter,Verse,Text'


def make_bible(tmp_path: Path, rows: list[tuple[int, int, int, str]]) -> Bible:
    lines = [HEADER] + [f'{i},Book,{b},{c},{v},"{t}"' for i, (b, c, v, t) in enumerate(rows, 1)]
    path = tmp_path / "invented.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return load_bible(path)


@pytest.fixture
def bible(tmp_path: Path) -> Bible:
    return make_bible(
        tmp_path,
        [
            (1, 1, 1, "Un zorro dijo [contra] el Árbol [Azul] con dos mil trescientas lunas"),
            (1, 1, 2, "El milagro del zorro"),
            (1, 1, 3, "Contaron ciento cuarenta y cuatro mil flores, y nada más."),
            (2, 1, 1, "Había dos mil trescientos zorros"),
            (66, 7, 4, "Oyó el número: ciento cuarenta y cuatro mil"),
        ],
    )


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        (0, ["cero"]),
        (1, ["uno"]),
        (21, ["veintiuno"]),
        (100, ["cien", "ciento"]),
        (101, ["ciento uno"]),
        (144000, ["ciento cuarenta y cuatro mil"]),
        (2300, ["dos mil trescientos", "dos mil trescientas"]),
        (999999, ["novecientos noventa y nueve mil novecientos noventa y nueve"]),
    ],
)
def test_number_words_edges(number, expected):
    forms = number_words(number)
    for form in expected:
        assert form in forms


def test_number_words_feminine_and_apocope_forms():
    assert "quinientas" in number_words(500)
    assert "quinientos" in number_words(500)
    assert "veintiuna" in number_words(21)
    assert "veintiún mil" in number_words(21000)
    assert "veintiuna mil" in number_words(21000)
    assert "cien mil" in number_words(100000)
    assert "mil" in number_words(1000)
    assert "treinta y un mil" in number_words(31000)
    assert "doscientas mil doscientas" in number_words(200200)


def test_number_words_out_of_range():
    with pytest.raises(ValueError):
        number_words(1_000_000)


def test_normalise_folds_accents_brackets_and_spaces():
    assert normalise("  Blasfemia [contra]  el Espíritu [Santo], ¡Ñu! ") == "blasfemia contra el espiritu santo nu"


@pytest.mark.parametrize("token", ["144.000", "144000", "144,000"])
def test_number_query_expansion(token):
    assert expand_query(token) == ["ciento cuarenta y cuatro mil"]


def test_expansion_both_genders_and_words_kept():
    assert expand_query("2.300") == ["dos mil trescientos", "dos mil trescientas"]
    assert expand_query("2300") == expand_query("2.300")
    assert expand_query("Dos mil trescientas") == ["dos mil trescientas"]
    assert expand_query("cada 2300 días")[0] == "cada dos mil trescientos dias"


def test_expansion_is_bounded():
    assert len(expand_query("1 21 31 101 201 301")) <= 16


def test_bracketed_verse_matches_plain_query(bible):
    result = search_text(bible, "dijo contra el arbol azul")
    assert [h["reference"] for h in result["hits"]] == ["GEN 1:1"]
    assert "[contra]" in result["hits"][0]["snippet"]


def test_number_query_finds_words_in_both_genders(bible):
    result = search_text(bible, "2.300")
    assert [h["reference"] for h in result["hits"]] == ["GEN 1:1", "EXO 1:1"]
    assert result["normalised_queries"] == ["dos mil trescientos", "dos mil trescientas"]
    found = search_text(bible, "144,000")
    assert [h["reference"] for h in found["hits"]] == ["GEN 1:3", "REV 7:4"]


def test_word_boundaries(bible):
    assert search_text(bible, "mil")["hits"][0]["reference"] == "GEN 1:1"
    refs = [h["reference"] for h in search_text(bible, "mil")["hits"]]
    assert "GEN 1:2" not in refs
    assert search_text(bible, "milag")["hits"] == []
    assert [h["reference"] for h in search_text(bible, "milagro")["hits"]] == ["GEN 1:2"]


def test_snippet_is_capped_and_around_the_match(tmp_path):
    long = " ".join(["relleno"] * 60) + " tesoro " + " ".join(["relleno"] * 60)
    bible = make_bible(tmp_path, [(1, 1, 1, long)])
    snippet = search_text(bible, "tesoro")["hits"][0]["snippet"]
    assert 100 < len(snippet) <= 160
    assert "tesoro" in snippet


def test_hit_cap_and_truncated_flag(tmp_path):
    bible = make_bible(tmp_path, [(1, 1, v, "palabra") for v in range(1, 26)])
    result = search_text(bible, "palabra", limit=100)
    assert len(result["hits"]) == 20
    assert result["truncated"] is True
    assert [h["reference"] for h in result["hits"]][:2] == ["GEN 1:1", "GEN 1:2"]
    small = search_text(bible, "palabra", limit=3)
    assert len(small["hits"]) == 3
    assert small["truncated"] is True
    assert "truncated" not in search_text(make_bible(tmp_path, [(1, 1, 1, "palabra")]), "palabra")


def test_book_range_by_code_and_order(bible):
    only_exo = search_text(bible, "zorros", book_from="EXO", book_to="exo")
    assert [h["reference"] for h in only_exo["hits"]] == ["EXO 1:1"]
    assert search_text(bible, "mil", book_from=2, book_to=65)["hits"][0]["reference"] == "EXO 1:1"
    tail = search_text(bible, "mil", book_from="REV")
    assert [h["reference"] for h in tail["hits"]] == ["REV 7:4"]
    head = search_text(bible, "ciento cuarenta y cuatro mil", book_to=1)
    assert [h["reference"] for h in head["hits"]] == ["GEN 1:3"]


def test_bad_inputs_return_errors_without_raising(bible):
    for query in ("", "   ", "..."):
        assert "error" in search_text(bible, query)
    assert "error" in search_text(bible, "x", book_from="XXX")
    assert "error" in search_text(bible, "x", book_from=67)
    assert "error" in search_text(bible, "x", book_from="REV", book_to="GEN")
    assert "error" in search_text(bible, "1000000")


def test_folding_cache_is_in_memory_only(bible, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    before = {p for p in tmp_path.rglob("*")}
    search_text(bible, "zorro")
    search_text(bible, "zorro")
    assert {p for p in tmp_path.rglob("*")} == before


def test_each_bible_object_has_its_own_fold(tmp_path):
    first = make_bible(tmp_path, [(1, 1, 1, "alfa")])
    other = tmp_path / "other"
    other.mkdir()
    second = make_bible(other, [(1, 1, 1, "beta")])
    assert search_text(first, "alfa")["hits"]
    assert search_text(second, "alfa")["hits"] == []


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        (16, ["dieciséis"]),
        (21, ["veintiuno", "veintiún", "veintiuna"]),
        (100, ["cien", "ciento"]),
        (101, ["ciento uno", "ciento un", "ciento una"]),
        (500, ["quinientos", "quinientas"]),
        (1000, ["mil"]),
        (1001, ["mil uno", "mil un", "mil una"]),
        (21000, ["veintiún mil", "veintiuna mil"]),
        (31000, ["treinta y un mil", "treinta y una mil"]),
        (144000, ["ciento cuarenta y cuatro mil"]),
        (
            200200,
            [
                "doscientos mil doscientos",
                "doscientas mil doscientos",
                "doscientos mil doscientas",
                "doscientas mil doscientas",
            ],
        ),
    ],
)
def test_number_words_exact_sets(number, expected):
    assert sorted(number_words(number)) == sorted(expected)


def test_space_grouped_number_when_the_query_is_only_that_number():
    assert expand_query("144 000") == ["ciento cuarenta y cuatro mil"]
    assert expand_query(" 2 300 ") == expand_query("2300")
    assert len(expand_query("1 21 31 101 201 301")[0].split()) >= 6


def test_query_truncation_keeps_a_form_of_every_number_and_is_reported(bible):
    queries = expand_query("1 21 31 101 201 301")
    assert len(queries) == 16
    assert queries[0] == "uno veintiuno treinta y uno ciento uno doscientos uno trescientos uno"
    assert any(q.startswith("una ") for q in queries)
    assert any(q.endswith("trescientos un") for q in queries)
    result = search_text(bible, "1 21 31 101 201 301")
    assert result["queries_truncated"] is True
    assert "queries_truncated" not in search_text(bible, "zorro")


@pytest.mark.parametrize(("limit", "count"), [(None, 20), (0, 1), (-5, 1), (2, 2), (500, 20)])
def test_limit_is_clamped(tmp_path, limit, count):
    bible = make_bible(tmp_path, [(1, 1, v, "palabra") for v in range(1, 30)])
    assert len(search_text(bible, "palabra", limit=limit)["hits"]) == count


@pytest.mark.parametrize("limit", ["abc", "5", True, False, 2.5, [3]])
def test_bad_limit_is_an_error_not_an_exception(bible, limit):
    assert "error" in search_text(bible, "zorro", limit=limit)


@pytest.mark.parametrize("book", [True, False])
def test_bool_is_not_a_book(bible, book):
    assert "error" in search_text(bible, "zorro", book_from=book)
    assert "error" in search_text(bible, "zorro", book_to=book)


def test_book_range_includes_both_ends(tmp_path):
    bible = make_bible(tmp_path, [(b, 1, 1, "palabra") for b in (1, 2, 3, 4)])
    refs = [h["reference"] for h in search_text(bible, "palabra", book_from="EXO", book_to=3)["hits"]]
    assert refs == ["EXO 1:1", "LEV 1:1"]


def test_exactly_sixteen_queries_is_not_truncated(bible):
    assert len(expand_query("500 y 500 y 500 y 500")) == 16
    assert "queries_truncated" not in search_text(bible, "500 y 500 y 500 y 500")


def test_more_than_sixteen_queries_is_truncated(bible):
    assert len(expand_query("500 y 500 y 500 y 500 y 500")) == 16
    assert search_text(bible, "500 y 500 y 500 y 500 y 500")["queries_truncated"] is True


def test_none_books_mean_first_and_last(bible):
    refs = [h["reference"] for h in search_text(bible, "mil", book_from=None, book_to=None)["hits"]]
    assert refs[0] == "GEN 1:1"
    assert refs[-1] == "REV 7:4"


def test_error_messages_cap_echoed_values(bible):
    junk = "x" * 500
    for kwargs in ({"book_from": junk}, {"book_to": junk}, {"limit": junk}):
        message = search_text(bible, "zorro", **kwargs)["error"]
        assert junk not in message
        assert len(message) < 200
        assert "…" in message
    assert len(str(search_text(bible, str(10**300))["error"])) < 200
