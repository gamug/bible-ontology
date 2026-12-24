"""Stage 1 of the gather-then-think agent: pivots from a question (invented data only)."""

import unicodedata

import pytest

from bible_ontology import answer_labels
from bible_ontology.navigator_tools import STOPWORDS
from bible_ontology.thinking_gather import Pivots, question_pivots

BOOKS = {"zeta": 7, "alfa": 3}


def test_labels_live_in_a_strands_free_module():
    pytest.importorskip("strands")
    from bible_ontology import navigator_strands

    assert navigator_strands.ANSWER_LABELS is answer_labels.ANSWER_LABELS
    assert navigator_strands.CONFIDENCE_LABELS is answer_labels.CONFIDENCE_LABELS
    assert answer_labels.ANSWER_LABELS["answer"] == "Respuesta"
    assert answer_labels.CONFIDENCE_LABELS["direct"] == "texto directo"


def test_empty_and_blank_questions_give_empty_pivots():
    assert question_pivots("", BOOKS) == Pivots((), (), (), (), (), ())
    assert question_pivots("  \n\t ", BOOKS) == Pivots((), (), (), (), (), ())


def test_number_with_dot_is_kept_whole():
    pivots = question_pivots("¿Quiénes son los 144.000 sellados y 1200 más?", BOOKS)
    assert pivots.numbers == ("144.000", "1200")


def test_reference_is_parsed_and_its_digits_are_not_numbers():
    pivots = question_pivots("¿Qué dice Zeta 3:4-6 sobre 40 días?", BOOKS)
    assert pivots.references == ((7_003_004, 7_003_006),)
    assert pivots.numbers == ("40",)


def test_quoted_phrases_straight_curly_and_angle():
    pivots = question_pivots('Dice "luz primera" y “tierra seca” y «agua viva»?', BOOKS)
    assert pivots.quotes == ("luz primera", "tierra seca", "agua viva")


def test_sentence_initial_question_word_is_not_a_name():
    pivots = question_pivots("¿Quién fue Melquisedec?", BOOKS)
    assert pivots.names == ("Melquisedec",)


def test_first_word_is_a_name_when_not_a_stopword_or_question_word():
    assert question_pivots("Ezequiel vio ruedas.", BOOKS).names == ("Ezequiel",)


def test_two_word_name_is_joined():
    pivots = question_pivots("¿Qué hizo el Espíritu Santo en Pentecostés?", BOOKS)
    assert "Espíritu Santo" in pivots.names
    assert "Pentecostés" in pivots.names


def test_sentence_initial_words_are_not_names_but_the_same_word_elsewhere_is():
    pivots = question_pivots("Hola. Cuál es Sión? Dime de Sión.", BOOKS)
    assert "Cuál" not in pivots.names
    assert "Sión" in pivots.names


def test_capital_word_opening_a_later_sentence_is_not_a_name():
    pivots = question_pivots("Hola. Dime de Sión.", BOOKS)
    assert pivots.names == ("Hola", "Sión")
    assert "Dime" not in pivots.names
    assert question_pivots("Dime de Sión.", BOOKS).names == ("Dime", "Sión")


def test_stopwords_of_three_or_more_letters_and_accented_ones_never_bound_a_window():
    pivots = question_pivots("para perdón sobre más gracia para más", BOOKS)
    assert pivots.windows
    for window in pivots.windows:
        words = window.split()
        assert words[0] not in {"para", "sobre", "más"} and words[-1] not in {"para", "sobre", "más"}
    assert "perdón sobre más gracia" in pivots.windows
    assert "para perdón" not in pivots.windows
    assert "gracia para" not in pivots.windows
    assert "gracia para más" not in pivots.windows


def test_windows_do_not_join_words_across_a_reference():
    pivots = question_pivots("¿Qué dice Zeta 3:4-6 sobre días santos?", BOOKS)
    assert not any("Zeta" in w.split() or ("dice" in w.split() and "días" in w.split()) for w in pivots.windows)
    assert "días santos" in pivots.windows


def test_nfd_question_is_normalised():
    nfd = unicodedata.normalize("NFD", "¿Qué es Sión? Perdón más tarde")
    assert nfd != unicodedata.normalize("NFC", nfd)
    pivots = question_pivots(nfd, BOOKS)
    assert pivots == question_pivots(unicodedata.normalize("NFC", nfd), BOOKS)
    assert "Sión" in pivots.names
    assert "Perdón" not in pivots.names


def test_pure_modules_import_no_strands():
    import ast
    import pathlib

    import bible_ontology

    root = pathlib.Path(bible_ontology.__file__).parent
    for name in ("thinking_gather.py", "answer_labels.py"):
        tree = ast.parse((root / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            modules = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            assert not any(m.split(".")[0] == "strands" for m in modules), name


def test_question_words_have_no_duplicates():
    from bible_ontology import thinking_gather

    assert len(thinking_gather.QUESTION_WORDS) == len(set(thinking_gather.QUESTION_WORDS))


def test_windows_never_start_or_end_with_a_stopword_and_longest_first():
    pivots = question_pivots("blasfemia contra el espíritu perdón", BOOKS)
    assert pivots.windows[0] == "blasfemia contra el espíritu"
    for window in pivots.windows:
        words = window.split()
        assert 2 <= len(words) <= 4
        assert words[0] not in STOPWORDS and words[-1] not in STOPWORDS
        assert len(words[0]) >= 3 and len(words[-1]) >= 3
    lengths = [len(w.split()) for w in pivots.windows]
    assert lengths == sorted(lengths, reverse=True)


def test_single_words_are_content_words_of_five_letters_or_more():
    pivots = question_pivots("El perdón de la blasfemia y sol", BOOKS)
    assert pivots.words == ("perdón", "blasfemia")


def test_spanish_accents_are_kept():
    pivots = question_pivots("¿Cuál es la oración del Señor niño?", BOOKS)
    assert "oración" in pivots.words
    assert "Señor" in pivots.names


def test_deterministic_and_in_question_order():
    question = "¿Dónde se habla de “agua viva” y de Zeta 1:1, Betania y 144.000 sellos?"
    assert question_pivots(question, BOOKS) == question_pivots(question, BOOKS)
    pivots = question_pivots(question, BOOKS)
    assert pivots.names == ("Betania",)
    assert pivots.words.index("habla") < pivots.words.index("sellos")


def test_question_opening_with_a_stopword_does_not_put_it_in_the_name():
    pivots = question_pivots("El Espíritu Santo habló en Betania", BOOKS)
    assert pivots.names == ("Espíritu Santo", "Betania")


def test_same_reference_twice_is_one_reference():
    assert question_pivots("Zeta 3:4 y Zeta 3:4", BOOKS).references == ((7_003_004, 7_003_004),)


def test_decimal_comma_splits_into_two_numbers():
    assert question_pivots("¿Cuánto es 1,5 de algo?", BOOKS).numbers == ("1", "5")


def test_reference_inside_a_quote_is_kept_in_quotes_and_parsed():
    pivots = question_pivots("Dice “Zeta 3:4 es claro” aquí", BOOKS)
    assert pivots.quotes == ("Zeta 3:4 es claro",)
    assert pivots.references == ((7_003_004, 7_003_004),)


def test_question_words_of_five_letters_or_more_are_not_single_word_pivots():
    found = question_pivots("Cuales son los pecados imperdonables? Quienes entran? Cuantos estan?", BOOKS)
    assert not {"cuales", "quienes", "cuantos"} & {w.lower() for w in found.words}
    assert "pecados" in found.words
