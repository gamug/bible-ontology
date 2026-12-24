"""Release publishing (adr-036): verify the staged files of both Hugging Face repositories against the manifest.

Nothing here uploads without being asked: `verify_staging` only lists and downloads. A token is only ever a constructor
argument of `HuggingFaceClient`; it is never printed, logged or put in a message (an error from the Hub is reported by
its type only, because its text may echo a request).
"""

import tempfile
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Protocol

from bible_ontology import manifest
from bible_ontology.manifest import ManifestError

GRAPH_REPOSITORY = "gamug/bible-ontology-graph"  # adr-034
RETRIEVAL_REPOSITORY = manifest.RETRIEVAL_REPOSITORY  # adr-035
STAGING_BRANCH = "staging"
MAIN_BRANCH = "main"
# Files a Hub repository holds besides the manifest's files: its README, the git attributes the Hub creates, and the copy
# of the manifest the owner may stage next to the data.
TOLERATED_FILES = frozenset({"README.md", ".gitattributes", "manifest.json"})


class PublishError(RuntimeError):
    """A publishing step failed; the message never holds a token."""


class HubClient(Protocol):
    """The Hub operations of adr-036, for one repository. Tests use an in-memory fake."""

    def list_files(self, branch: str) -> list[str]: ...

    def download(self, branch: str, path: str, dest: Path) -> None: ...

    def upload(self, branch: str, path: str, data: bytes) -> None: ...

    def merge(self, source: str, target: str) -> None: ...

    def commit_id(self, branch: str) -> str: ...

    def merge_commit_of(self, staging_commit: str) -> str: ...


def _safe(path: str) -> bool:
    parts = PurePosixPath(path).parts
    plain = not any(c in path for c in ("\\", ":", "\n", "\r", "\0"))
    return bool(parts) and not PurePosixPath(path).is_absolute() and ".." not in parts and plain


def _shown(path: str) -> str:
    """A path as one printable token, so a listed name with a line break cannot split a refusal line."""
    return path.encode("unicode_escape").decode("ascii")


def _verify_repository(
    label: str, client: HubClient, expected: dict[str, dict], folder: Path, branch: str = STAGING_BRANCH
) -> list[str]:
    """Download every expected file into `folder`, comparing bytes then SHA-256; one line per refusal."""
    lines = []
    try:
        listed = set(client.list_files(branch))
    except Exception as error:  # noqa: BLE001  the type only: the text of a Hub error may echo a request
        return [f"{label}: the {branch} branch cannot be listed ({type(error).__name__})"]
    for path in sorted(listed - set(expected) - TOLERATED_FILES):
        lines.append(f"{label}/{_shown(path)}: the file is not listed in the manifest")
    for path, entry in sorted(expected.items()):
        if not _safe(path):
            lines.append(f"{label}/{path}: the manifest path is not a plain relative path")
            continue
        if path not in listed:
            lines.append(f"{label}/{path}: the file is missing from the {branch} branch")
            continue
        dest = folder / path
        try:
            client.download(branch, path, dest)
            data = dest.read_bytes()
        except Exception as error:  # noqa: BLE001
            lines.append(f"{label}/{path}: the file cannot be downloaded ({type(error).__name__})")
            continue
        if "bytes" in entry and len(data) != entry["bytes"]:
            lines.append(f"{label}/{path}: the file has {len(data)} bytes, the manifest says {entry['bytes']}")
        elif sha256(data).hexdigest() != entry.get("sha256"):
            lines.append(f"{label}/{path}: the SHA-256 does not match the manifest")
    return lines


def verify_staging(
    data: dict, graph_client: HubClient, retrieval_client: HubClient | None, keep_dir=None, *, pins=None, notes=None
) -> list[str]:
    """Refusal lines for the staging branches against the manifest `data`; an empty list means verified.

    The files are downloaded into a temporary folder that is removed afterwards, or into `keep_dir/graph` and
    `keep_dir/retrieval` when `keep_dir` is given (the later SHACL step reads them there). When every file is
    present and matches, `manifest.check` runs over the downloaded folders, the retrieval record included; the notes it
    returns about checks that could not run (pyarrow missing) are appended to `notes` when a list is given, so the
    caller can show that "verified" skipped them. Without a `retrieval_client` the retrieval repository is not looked at
    (a release with no retrieval record); with one, its files must match the record, or be absent when there is none.
    """
    graph_expected = {s["path"]: s for s in data.get("shards", [])}
    retrieval = data.get("retrieval")
    retrieval_expected = {f["path"]: f for f in retrieval["files"]} if retrieval else {}

    def run(root: Path) -> list[str]:
        graph_dir, retrieval_dir = root / "graph", root / "retrieval"
        graph_dir.mkdir(parents=True, exist_ok=True)
        retrieval_dir.mkdir(parents=True, exist_ok=True)
        lines = _verify_repository("graph", graph_client, graph_expected, graph_dir)
        if retrieval_client is not None:
            lines += _verify_repository("retrieval", retrieval_client, retrieval_expected, retrieval_dir)
        if lines:
            return lines
        try:
            found = manifest.check(data, graph_dir, pins=pins, retrieval=retrieval_dir if retrieval else None)
        except ManifestError as error:
            return [f"manifest: {' '.join(str(error).split())}"]
        if notes is not None:
            notes.extend(found or [])
        return []

    if keep_dir is not None:
        return run(Path(keep_dir))
    with tempfile.TemporaryDirectory(prefix="bible-ontology-staging-") as temp:
        return run(Path(temp))


class HuggingFaceClient:
    """`HubClient` over `huggingface_hub` for one dataset repository. The token is only a constructor argument."""

    def __init__(self, repository: str, token: str | None = None):
        from huggingface_hub import HfApi  # lazily: the group `publish` is not installed everywhere

        self.repository = repository
        self._api = HfApi(token=token)

    def __repr__(self) -> str:
        return f"HuggingFaceClient({self.repository!r})"

    def list_files(self, branch: str) -> list[str]:
        return sorted(self._api.list_repo_files(self.repository, repo_type="dataset", revision=branch))

    def download(self, branch: str, path: str, dest: Path) -> None:
        from huggingface_hub import hf_hub_download

        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as temp:
            cached = hf_hub_download(
                self.repository,
                path,
                repo_type="dataset",
                revision=branch,
                local_dir=temp,
                token=self._api.token,
            )
            dest.write_bytes(Path(cached).read_bytes())

    def upload(self, branch: str, path: str, data: bytes) -> None:
        self._api.upload_file(
            path_or_fileobj=data,
            path_in_repo=path,
            repo_id=self.repository,
            repo_type="dataset",
            revision=branch,
        )

    def merge(self, source: str, target: str) -> None:
        raise PublishError("merge is not implemented yet (TASK-126)")

    def commit_id(self, branch: str) -> str:
        return self._api.repo_info(self.repository, repo_type="dataset", revision=branch).sha

    def merge_commit_of(self, staging_commit: str) -> str:
        raise PublishError("merge_commit_of is not implemented yet (TASK-126)")
