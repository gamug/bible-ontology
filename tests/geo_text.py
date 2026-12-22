"""Invented geocoding JSON Lines in the files' layout, shared by the reader and importer tests."""

import json

WIKIDATA = "s1"
TIPNR = "s2"


def sources() -> str:
    rows = [
        {"id": WIKIDATA, "display_name": "Wikidata", "type": "website"},
        {"id": TIPNR, "display_name": "Translators Individualised Proper Names with all References", "type": "dataset"},
        {"id": "s3", "display_name": "A Book (1999)", "type": "book"},
    ]
    return "\n".join(json.dumps(r) for r in rows) + "\n"


def modern(*places: tuple[str, str | None]) -> str:
    """Each place is (id, type of its coordinates source); None gives it no source."""
    rows = []
    for ident, kind in places:
        row = {"id": ident, "friendly_id": ident, "lonlat": "35.0,31.0"}
        if kind:
            row["coordinates_source"] = {"id": "Q1", "source_id": "s9", "type": kind}
        rows.append(row)
    return "\n".join(json.dumps(r) for r in rows) + "\n"


def resolution(basis: str | None = "m1", lonlat: str | None = "35.2,31.5") -> dict:
    out: dict = {"type": "river", "lonlat_type": "point"}
    if basis:
        out["modern_basis_id"] = basis
    if lonlat:
        out["lonlat"] = lonlat
    return out


def ancient(ident: str, *identifications: tuple[int, list[dict]], wikidata: str | None = None, tipnr=None) -> str:
    """One ancient place; each identification is (time_total, resolutions)."""
    linked: dict = {}
    if wikidata:
        linked[WIKIDATA] = {"id": wikidata}
    if tipnr:
        linked[TIPNR] = {"id": tipnr}
    row = {
        "id": ident,
        "friendly_id": f"Name {ident}",
        "linked_data": linked,
        "identifications": [
            {"id": f"m{n}", "score": {"time_total": total, "vote_total": 1}, "resolutions": resolutions}
            for n, (total, resolutions) in enumerate(identifications, start=1)
        ],
    }
    return json.dumps(row) + "\n"
