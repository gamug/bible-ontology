"""Invented TIPNR text in the file's layout, shared by the reader and importer tests."""

from bible_ontology.tipnr import DASH

ALEPH = "\u05d0"


def row(*columns: str) -> str:
    return "\t".join(columns)


def strong(number="H9001", original=ALEPH) -> str:
    return f"{number}\u00ab{number}={original}"


def person(
    tag="Zorin@Gen.1.1-Exo=H9001", *, kind="Male", parents="", siblings="", partners="", offspring="", tribe=">"
):
    return row(tag, "A man of the patriarchs", parents, siblings, partners, offspring, tribe, "#summary", kind)


def place(tag="Oreb@Gen.1.1=H9002", link="https://www.google.com/maps/@33.5,36.2,14z"):
    return row(tag, "Oreb", "", "", link, "https://x/@33.5,36.2", ">", "#summary", "Place")


def form(significance="Named", unique="Zorin@Gen.1.1-Exo", dstrong=None, translated="Zorin", refs="Gen.1.1"):
    return row(f"{DASH} {significance}", unique, dstrong or strong(), translated, refs)


FIELDS = ["@Briefest= ", "@Brief= Short note", "@Short= One sentence.", "@Article= A paragraph.", "@Ambiguity="]


AI_NOTES = (
    "* @Briefest= a few words, not dated in the header.",
    "* @Brief= a short note.  Adapted from the output by Claude 3 Opus AI in April 2024  ",
    "* @Short= one sentence.  Adapted from the output by Claude 3 Opus AI in April 2024",
    "* @Article= paragraphs.  Adapted from the output by Claude 3 Opus AI in April 2024",
)  # the lines of the header that state the model and date, in the file's layout (invented words)
PREAMBLE_WITH_NOTES = ("licence text", *AI_NOTES, "")


def document(*records: list[str], preamble=("licence text", "")) -> str:
    """A preamble, one template record as in the real file, then the records given."""
    lines = [*preamble, "$==========PERSON(s)", row("UnifiedName=uStrong", "Description"), "free documentation line"]
    for record in records:
        lines.append("$========== " + record[0])
        lines.extend(record[1:])
    return "\n".join(lines) + "\n"


def zorin(**kwargs) -> list[str]:
    refs = "Gen.1.1; Gen.1.2a; Gen.1.2b; Exo.3.4"
    total = row(f"{DASH} Total", "Zorin", "Zorin", "H9001", "Gen.1.1; 2ff", "4")
    return ["PERSON(s)", person(**kwargs), form(refs=refs), total, *FIELDS]
