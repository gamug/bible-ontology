"""Invented TVTMS text in the file's layout, for the reader and importer tests."""

HEADER = "$Section (in Eng refs)\tEnglish KJV\tHebrew\tLatin\tGreek\tUnidivided or others eg Greek2, Slavonic etc...."


def row(*cells: str) -> str:
    return "\t".join(cells)


def section(ref: str, columns: tuple[str, ...], *rows: str) -> list[str]:
    """A section header, a test line as the file has, the rows, and the blank line that ends it."""
    return [row(f"${ref}", *columns), row("TEST: If...", *("Gen.1:1=Last",) * len(columns)), *rows, ""]


def document(*sections: list[str], after=()) -> str:
    """A preamble, the condensed part holding the sections, then an expanded part that must never be read."""
    lines = ["TVTMS invented", "licence text", "", "#DataStart(Condensed)", HEADER, "'=====", ""]
    for part in sections:
        lines.extend(part)
    lines += ["#DataEnd(Condensed)", "", "2) EXPANDED VERSION", *after]
    return "\n".join(lines) + "\n"


FOUR = ("English KJV", "Hebrew", "Latin", "Greek")
