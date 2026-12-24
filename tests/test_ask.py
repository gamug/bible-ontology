"""TASK-133: the console agent over invented shards, an invented CSV, a fake retriever and a fake chat."""

import contextlib
import hashlib
import inspect
import io
import json
from pathlib import Path

import pytest
import rdflib

from bible_ontology import ask, disambiguate, grag_agent, graph_store
from bible_ontology.grag_agent import GragError
from bible_ontology.passage import BO as _BO
from bible_ontology.retrieval_search import Hit, NameHit, SearchError
from bible_ontology.retrieval_vectors import VectorError

BO = str(_BO)
EX = "http://example.org/"
KEY = "sk-fake-key-123"
HEAD = (
    f"@prefix bo: <{BO}> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n@prefix ex: <http://example.org/> .\n"
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
)
ONTOLOGY = HEAD + "bo:parentOf a owl:ObjectProperty ; bo:chainable true .\n"
FAMILY = (
    HEAD
    + """
ex:abraham a bo:Person ; bo:labelEn "Abraham" ; bo:parentOf ex:isaac .
ex:isaac a bo:Person ; bo:labelEn "Isaac" .
ex:c1 a bo:Claim ; bo:claimSubject ex:abraham ; bo:claimPredicate bo:parentOf ; bo:claimObject ex:isaac ;
    bo:backedBy ex:p1 ; bo:source ex:src1 .
ex:src1 a bo:Source ; bo:sourceName "Invented family" ; bo:licence "CC0" ; bo:attribution "Nobody" .
ex:p1 a bo:Passage ; bo:fromOrdinal "1001001"^^xsd:integer ; bo:toOrdinal "1001001"^^xsd:integer .
"""
)
CSV = """Invented title

"Verse ID","Book Name","Book Number",Chapter,Verse,Text
1,Alfa,1,1,1,verse one
"""
FEATURES = json.dumps({"entities": ["Abraham"], "topics": [], "references": [], "relations": [], "language": "en"})
ANSWER = "Abraham was the father of Isaac [GEN 1:1]."


class FakeRetriever:
    def __init__(self):
        self.tops = []

    def search(self, question, top=3):
        self.tops.append(top)
        return {"AiDescription": [Hit(0.9, "a", EX + "abraham", "d")]}

    def names(self, question, limit=5):
        return [NameHit("Abraham", "Person", EX + "n1", EX + "abraham")]


class FakeChat:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.sent = []

    def __call__(self, messages):
        self.sent.append(messages)
        return self.replies.pop(0)


class Typed:
    def __init__(self, *lines):
        self.lines = list(lines)

    def __call__(self, prompt):
        if not self.lines:
            raise EOFError
        return self.lines.pop(0)


def build_world(tmp_path):
    """The invented shards, ontology and CSV in the folder; a plain helper so a subprocess can use it too."""
    shard = tmp_path / "build" / "alpha" / "family-0001.ttl"
    shard.parent.mkdir(parents=True)
    shard.write_text(FAMILY, encoding="utf-8", newline="\n")
    entry = {"rdflib": rdflib.__version__, "sha256": hashlib.sha256(shard.read_bytes()).hexdigest(), "triples": 1}
    (tmp_path / "build" / "alpha.triples.json").write_text(json.dumps({shard.name: entry}), encoding="utf-8")
    (tmp_path / "build" / "alpha.done").write_text("done", encoding="utf-8")
    (tmp_path / "ontology").mkdir()
    (tmp_path / "ontology" / "edges.ttl").write_text(ONTOLOGY, encoding="utf-8")
    (tmp_path / "bible.csv").write_text(CSV, encoding="utf-8")
    return tmp_path


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # a `.env` in the repository must not leak into a test
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    return build_world(tmp_path)


def args(world, *extra):
    return [
        "--build", str(world / "build"), "--ontology", str(world / "ontology"),
        "--index", str(world / "index.sqlite"), "--bible", str(world / "bible.csv"), "--no-progress", *extra,
    ]  # fmt: skip


def run(world, lines, *extra, chat=None, retriever=None):
    out, err = io.StringIO(), io.StringIO()
    chat = chat if chat is not None else FakeChat(FEATURES, ANSWER)
    with contextlib.redirect_stderr(err):
        code = ask.main(
            args(world, *extra),
            retriever=retriever or FakeRetriever(),
            chat=chat,
            input_fn=Typed(*lines),
            out=out,
        )
    return code, out.getvalue(), err.getvalue(), chat


def test_a_question_prints_the_answer_then_the_references(world):
    code, out, _, _ = run(world, ["Who is Abraham?"])
    assert code == 0
    assert ANSWER in out
    assert out.index(ANSWER) < out.index("GEN 1:1", out.index(ANSWER) + len(ANSWER))


def test_the_warning_is_printed_once_at_the_start(world):
    _, out, _, _ = run(world, ["one", "two"], chat=FakeChat(FEATURES, ANSWER, FEATURES, ANSWER))
    assert out.count("DeepSeek") == 1
    assert out.index("DeepSeek") < out.index(ANSWER)
    assert "question" in out and "verse" in out


def test_show_evidence_prints_what_is_sent(world):
    _, out, _, chat = run(world, ["Who is Abraham?"], "--show-evidence")
    sent = chat.sent[-1][-1]["content"]
    assert "verse one" in sent
    assert "verse one" in out.split(ANSWER)[0]


def test_without_show_evidence_the_verse_text_is_not_printed(world):
    _, out, _, _ = run(world, ["Who is Abraham?"])
    assert "verse one" not in out


@pytest.mark.parametrize("line", ["", "/quit"])
def test_an_empty_line_or_quit_leaves(world, line):
    code, _out, _, chat = run(world, [line, "never read"])
    assert code == 0 and chat.sent == []


def test_the_end_of_the_input_and_ctrl_c_leave(world):
    assert run(world, [])[0] == 0

    def interrupted(prompt):
        raise KeyboardInterrupt

    code = ask.main(args(world), retriever=FakeRetriever(), chat=FakeChat(), input_fn=interrupted, out=io.StringIO())
    assert code == 0


def test_a_missing_bible_file_exits_2_naming_the_file(world):
    (world / "bible.csv").unlink()
    code, _out, err, _ = run(world, ["q"])
    assert code == 2 and "bible.csv" in err and "Traceback" not in err and err.count("\n") == 1


def test_a_missing_build_folder_exits_2_naming_the_command(world):
    code, _, err, _ = run(world, ["q"], "--build", str(world / "nowhere"))
    assert code == 2 and "bible_ontology.convert" in err and "Traceback" not in err


def test_a_missing_dataset_exits_2_before_the_model_loads(world):
    def make_encoder(*a, **k):
        raise AssertionError("the model must not load")

    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = ask.main(
            [*args(world), "--retrieval", str(world / "none")],
            chat=FakeChat(),
            input_fn=Typed(),
            out=io.StringIO(),
            make_encoder=make_encoder,
        )
    assert code == 2 and "retrieval" in err.getvalue()


def test_a_missing_bible_file_exits_before_the_model_loads(world):
    (world / "bible.csv").unlink()
    (world / "ret").mkdir()

    def make_encoder(*a, **k):
        raise AssertionError("the model must not load")

    with contextlib.redirect_stderr(io.StringIO()):
        code = ask.main(
            [*args(world), "--retrieval", str(world / "ret")],
            chat=FakeChat(),
            input_fn=Typed(),
            out=io.StringIO(),
            make_encoder=make_encoder,
        )
    assert code == 2


def test_a_missing_key_exits_1_naming_the_variable_only(world, monkeypatch):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err):
        code = ask.main(args(world), retriever=FakeRetriever(), input_fn=Typed("q"), out=out)
    assert code == 1
    assert "LLM_API_KEY" in err.getvalue() and "Traceback" not in err.getvalue() and err.getvalue().count("\n") == 1


def test_the_key_never_reaches_the_output_or_the_error_stream(world, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", KEY)
    seen = {}
    fake = FakeChat(FEATURES, ANSWER)

    def make_chats(key, *a, **k):
        seen["key"] = key
        return fake, fake

    monkeypatch.setattr(ask, "make_chats", make_chats)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stderr(err):
        code = ask.main([*args(world), "--show-evidence"], retriever=FakeRetriever(), input_fn=Typed("q"), out=out)
    assert code == 0 and seen["key"] == KEY
    assert KEY not in out.getvalue() + err.getvalue()
    assert KEY not in json.dumps(fake.sent)


def test_a_failing_question_prints_one_line_and_the_loop_continues(world):
    class Broken(FakeRetriever):
        def __init__(self, errors):
            super().__init__()
            self.errors = list(errors)

        def search(self, question, top=3):
            if self.errors:
                raise self.errors.pop(0)
            return super().search(question, top)

    errors = [GragError("features: broke"), SearchError("search broke"), VectorError("vector broke")]
    chat = FakeChat(*([FEATURES] * 3), FEATURES, ANSWER)
    code, out, err, _ = run(world, ["a", "b", "c", "d"], chat=chat, retriever=Broken(errors))
    assert code == 0 and ANSWER in out
    assert err.count("\n") == 3 and "features: broke" in err and "search broke" in err and "vector broke" in err
    assert "Traceback" not in err


def test_depth_and_top_reach_the_agent(world, monkeypatch):
    seen = {}
    real = grag_agent.answer

    def spy(*a, **k):
        seen.update(k)
        return real(*a, **k)

    monkeypatch.setattr(ask, "answer", spy)
    run(world, ["q"], "--depth", "3", "--top", "5")
    assert seen["depth"] == 3 and seen["top"] == 5


def test_depth_reaches_traverse(world, monkeypatch):
    depths = []
    real = grag_agent.traverse

    def spy(store, seeds, depth=2, max_nodes=200):
        depths.append(depth)
        return real(store, seeds, depth, max_nodes)

    monkeypatch.setattr(grag_agent, "traverse", spy)
    run(world, ["q"], "--depth", "4")
    assert depths and set(depths) == {4}


def test_the_index_is_reused_and_rebuild_parses_every_shard_again(world):
    first = run(world, [])[1]
    second = run(world, [])[1]
    again = run(world, [], "--rebuild-index")[1]
    assert "1 shards parsed" in first
    assert "0 shards parsed" in second
    assert "1 shards parsed" in again


def test_the_depth_and_top_must_be_positive(world):
    with pytest.raises(SystemExit):
        ask.main([*args(world), "--depth", "0"], retriever=FakeRetriever(), chat=FakeChat())


def test_a_rerun_over_unchanged_shards_calls_parse_shard_zero_times(world, monkeypatch):
    run(world, [])
    calls = []
    real = graph_store.parse_shard
    monkeypatch.setattr(graph_store, "parse_shard", lambda *a: calls.append(a) or real(*a))
    run(world, [])
    assert calls == []


def test_nothing_is_written_besides_the_index(world):
    before = {p for p in Path(world).rglob("*")}
    run(world, ["q"])
    assert {p for p in Path(world).rglob("*")} - before == {world / "index.sqlite"}


@pytest.mark.parametrize("error", [disambiguate.RunError("secret provider text")])
def test_a_provider_or_network_failure_prints_one_line_and_the_loop_continues(world, error):
    class Failing(FakeChat):
        def __call__(self, messages):
            if not self.sent:
                self.sent.append(messages)
                raise error
            return super().__call__(messages)

    code, out, err, _ = run(world, ["a", "b"], chat=Failing(FEATURES, ANSWER))
    assert code == 0 and ANSWER in out
    assert err.count("\n") == 1 and "Traceback" not in err and "secret provider text" not in err


def test_a_missing_key_exits_before_the_index_is_built(world):
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = ask.main(args(world), retriever=FakeRetriever(), input_fn=Typed("q"), out=io.StringIO())
    assert code == 1 and not (world / "index.sqlite").exists()


def test_the_per_node_default_is_20():
    assert inspect.signature(grag_agent.route_passages).parameters["per_node"].default == 20


@pytest.mark.parametrize("error", [OSError("secret boom"), ValueError("secret json"), KeyError("secret")])
def test_an_unexpected_network_or_parse_error_prints_one_line_and_the_loop_continues(world, error):
    class Failing(FakeRetriever):
        failed = False

        def search(self, question, top=3):
            if not self.failed:
                self.failed = True
                raise error
            return super().search(question, top)

    code, out, err, _ = run(world, ["a", "b"], chat=FakeChat(FEATURES, FEATURES, ANSWER), retriever=Failing())
    assert code == 0 and ANSWER in out
    assert err.count("\n") == 1 and "Traceback" not in err and "secret" not in err


def test_top_reaches_the_retriever_end_to_end(world):
    retriever = FakeRetriever()
    run(world, ["q"], "--top", "5", retriever=retriever)
    assert retriever.tops == [5]


@pytest.mark.parametrize("target", ["build_index", "load_bible"])
def test_ctrl_c_while_the_index_or_the_bible_loads_exits_130(world, monkeypatch, target):
    def interrupted(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(ask, target, interrupted)
    code, _, err, _ = run(world, ["q"])
    assert code == 130 and err.count("\n") == 1 and "Traceback" not in err
