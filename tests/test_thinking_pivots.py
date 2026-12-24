"""Stage 1 of the gather-then-think agent: pivots from a question (invented data only)."""

from bible_ontology import answer_labels, navigator_strands
from bible_ontology.navigator_tools import STOPWORDS
from bible_ontology.thinking_gather import Pivots, question_pivots

BOOKS = {"zeta": 7, "alfa": 3}


def test_labels_live_in_a_strands_free_module():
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


def test_names_after_sentence_end_are_still_names_but_initial_question_word_is_not():
    pivots = question_pivots("Hola. Cuál es Sión? Dime de Sión.", BOOKS)
    assert "Cuál" not in pivots.names
    assert "Sión" in pivots.names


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
