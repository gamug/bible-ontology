"""Invented cross-reference text in the file's layout, shared by the reader and importer tests."""


def table(*rows: tuple[str, str, int | str]) -> str:
    """The header and one tab-separated row for each (from, to, votes)."""
    head = "From Verse\tTo Verse\tVotes\t#www.openbible.info CC-BY 2026-12-21"
    return "\n".join([head, *("\t".join(str(cell) for cell in row) for row in rows)]) + "\n"
