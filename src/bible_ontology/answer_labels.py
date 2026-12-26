"""Answer and confidence labels: the one fixed table of the gather-then-think agent (no Strands import).

Design `docs/design/grag-church.md` section 7.1 (decision 13): every heading, mark and value the reader sees is a
constant here, Spanish by default and English for an English answer; the model writes none of them. The wording is the
Designer's proposal for the owner to change here and nowhere else.
"""

# key -> (Spanish, English)
LABELS: dict[str, tuple[str, str]] = {
    "premise": ("Sobre la premisa de la pregunta", "About the premise of the question"),
    "answer": ("Respuesta", "Answer"),
    "theme": ("Tema de fondo", "Underlying theme"),
    "readings": (
        "Lecturas posibles (la evidencia reunida no lo resuelve)",
        "Possible readings (the evidence collected does not settle it)",
    ),
    "not_covered": ("La evidencia reunida no cubre este tema.", "The evidence collected does not cover this theme."),
    "missing": ("Lo que no se encontró", "What was not found"),
    "coverage": ("Cobertura", "Coverage"),
    "supported": ("respaldado", "supported"),
    "partial": ("parcial", "partial"),
    "not-found": ("no encontrado", "not found"),
    "unknown": ("sin determinar", "unknown"),
    "evidence": ("Evidencia", "Evidence"),
    "also": ("También en la evidencia", "Also in the evidence"),
    "numbering": ("En otras Biblias se numera", "Numbered in other Bibles as"),
    "related": ("Temas relacionados", "Related topics"),
    "graph_label": ("etiqueta del grafo", "graph label"),
    "user_voted": ("votada por usuarios", "user-voted"),
    "clarify": ("Para enfocar su próxima pregunta:", "To focus your next question:"),
    "near": ("cerca en el grafo:", "near it in the graph:"),
    "ask_for": (
        "indique una persona, un lugar o un pasaje.",
        "name a person, a place or a passage.",
    ),
    "direct": ("texto directo", "direct text"),
    "inferred": ("inferido de varios textos", "inferred from several texts"),
    "graph": ("dato del grafo", "graph fact"),
}
COVERAGE_VALUES = ("supported", "partial", "not-found", "unknown")

# The Spanish values the navigator prompt and the older tests use.
ANSWER_LABELS = {key: LABELS[key][0] for key in ("answer", "evidence", "missing")}
CONFIDENCE_LABELS = {key: LABELS[key][0] for key in ("direct", "inferred", "graph")}

_ENGLISH = {"en", "eng", "english"}
_SPANISH = {"es", "spa", "spanish", "espanol", "español", "castellano"}


def label_column(language: str) -> str:
    """`en` for an English answer language (code or name), `es` for everything else."""
    return "en" if str(language).strip().casefold() in _ENGLISH else "es"


def is_known_language(language: str) -> bool:
    """False when the language has no column of its own, so the Spanish one is used (the caller notes it)."""
    name = str(language).strip().casefold()
    return not name or name in _ENGLISH or name in _SPANISH


def label(key: str, column: str = "es") -> str:
    """The printed text of a key in a column (`es` or `en`)."""
    return LABELS[key][1 if column == "en" else 0]
