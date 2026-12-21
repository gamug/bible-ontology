"""The pinned inputs of every conversion, read from sources.toml (adr-004, adr-014)."""

import re
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

PINS = Path(__file__).parents[2] / "sources.toml"
_SHA256 = re.compile(r"[0-9a-f]{64}")
_PLAIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")  # a file or folder name, never a path


class PinError(ValueError):
    """The pin file is faulty; nothing may be fetched with it."""


@dataclass(frozen=True)
class InputFile:
    name: str
    url: str
    sha256: str


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    version: str
    licence: str
    attribution: str
    source_url: str
    change_note: str
    files: tuple[InputFile, ...]


def _record(cls, values: dict, where: str, **given):
    """Build a record whose other fields are exactly the non-blank strings of `values`."""
    wanted = {f.name for f in fields(cls)} - set(given)
    if set(values) != wanted:
        raise PinError(f"{where}: fields must be {sorted(wanted)}, got {sorted(values)}")
    if not all(isinstance(v, str) and v.strip() for v in values.values()):
        raise PinError(f"{where}: every field is a non-blank string")
    return cls(**values, **given)


def _file(values: dict, where: str) -> InputFile:
    file = _record(InputFile, values, where)
    if not _PLAIN_NAME.fullmatch(file.name):
        raise PinError(f"{where}: {file.name!r} is not a plain file name")
    if not file.url.startswith(("https://", "file:")):
        raise PinError(f"{where}: {file.name} must be fetched over https")
    if not _SHA256.fullmatch(file.sha256):
        raise PinError(f"{where}: {file.name} needs a lower-case SHA-256")
    return file


def load_pins(path: Path = PINS) -> dict[str, Source]:
    with path.open("rb") as handle:
        table = tomllib.load(handle).get("sources", {})
    if not table:
        raise PinError(f"{path.name}: no sources")
    pins = {}
    for key, values in table.items():
        if not _PLAIN_NAME.fullmatch(key):
            raise PinError(f"{key!r} is not a plain source id")
        entries = values.pop("files", [])
        files = tuple(_file(entry, key) for entry in entries)
        if not files or len({f.name for f in files}) != len(files):
            raise PinError(f"{key}: at least one file, each named once")
        pins[key] = _record(Source, values, key, id=key, files=files)
    return pins
