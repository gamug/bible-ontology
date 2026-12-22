"""Invented topic score text in the file's layout, shared by the reader and importer tests."""


def table(*rows: tuple[str, str, int | str]) -> str:
    head = "Topic\tOSIS\tQuality Score (based on percentage of votes for the passage)\t# Generated 2026-12-21."
    return "\n".join([head, *("\t".join(str(cell) for cell in row) for row in rows)]) + "\n"
