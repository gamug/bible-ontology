"""The release manifest (adr-034): the records of sources.toml, the shards and the accepted risks."""

from bible_ontology.pins import Source


def source_records(pins: dict[str, Source]) -> list[dict]:
    """One record per source, sorted by key. pins.load_pins already refuses a missing licence or attribution."""
    return [
        {
            "key": key,
            "name": source.name,
            "version": source.version,
            "licence": source.licence,
            "attribution": source.attribution,
            "sourceUrl": source.source_url,
            "changeNote": source.change_note,
            "files": [{"name": f.name, "sha256": f.sha256} for f in source.files],
        }
        for key, source in sorted(pins.items())
    ]
