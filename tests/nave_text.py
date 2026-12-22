"""Invented Nave's CSV text in the file's layout, shared by the reader and importer tests."""

import csv
import io


def document(*entries: tuple[str, str]) -> str:
    """A CSV with the header and one row for each (heading, entry); the section is the heading's letter."""
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["section", "subject", "entry"])
    for subject, entry in entries:
        writer.writerow([subject[0], subject, entry])
    return "\ufeff" + out.getvalue()


def lines(*texts: str) -> str:
    return "\n".join(texts)
