"""Answer and confidence labels shared by the navigator and the gather-then-think agent (no Strands import)."""

# Proposed labels, the owner has not fixed them (design decision 9): change them here and nowhere else.
ANSWER_LABELS = {"answer": "Respuesta", "evidence": "Evidencia", "missing": "Lo que no se encontró"}
CONFIDENCE_LABELS = {
    "direct": "texto directo",
    "inferred": "inferido de varios textos",
    "graph": "dato del grafo",
}
