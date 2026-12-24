"""Release publishing (adr-036): verify the staged files of both Hugging Face repositories against the manifest.

Nothing here uploads without being asked: `verify_staging` only lists and downloads. A token is only ever a constructor
argument of `HuggingFaceClient`; it is never printed, logged or put in a message (an error from the Hub is reported by
its type only, because its text may echo a request).
"""

import argparse
import contextlib
import copy
import json
import os
import sys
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
_PROMOTE_TITLE = "Promote staging "  # the title of the commit `HuggingFaceClient.merge` makes on `main`


class PublishError(RuntimeError):
    """A publishing step failed; the message never holds a token."""


class HubClient(Protocol):
    """The Hub operations of adr-036, for one repository. Tests use an in-memory fake."""

    def list_files(self, branch: str) -> list[str]: ...

    def download(self, branch: str, path: str, dest: Path) -> None: ...

    def upload(self, branch: str, path: str, data: bytes) -> None: ...

    def merge(self, source: str, target: str) -> None:
        """Make `target` hold every file of `source` in one new commit on `target`."""
        ...

    def commit_id(self, branch: str) -> str: ...

    def merge_commit_of(self, staging_commit: str) -> str:
        """The commit of `main` that holds the staging commit `staging_commit`, or '' when it is not merged yet.

        It never raises for "not merged": the empty string is the one convention. It finds the merge commit even after
        later commits (the manifest copy) sit on top of it, so a rerun can recover the revision.
        """
        ...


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


def check_release(data: dict) -> None:
    """Refuse a manifest copy that is not ready to publish: a null or empty `datasetRevision`, or a retrieval record
    without its `revision`. The committed manifest may keep `null`; only the published copy goes through this."""
    revision = data.get("datasetRevision")
    if not isinstance(revision, str) or not revision.strip():
        raise PublishError("release check: datasetRevision is null or empty")
    retrieval = data.get("retrieval")
    if retrieval is not None:
        value = retrieval.get("revision")
        if not isinstance(value, str) or not value.strip():
            raise PublishError("release check: the retrieval record has no revision")


def _serialise(data: dict) -> bytes:
    """The same JSON style as `manifest.write_manifest`."""
    return (json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


@contextlib.contextmanager
def _by_type(label: str, what: str):
    """Turn any client error into a `PublishError` that names the type only: the text may echo a token."""
    try:
        yield
    except PublishError:
        raise
    except Exception as error:  # noqa: BLE001 - by type only
        raise PublishError(f"{label}: {what} failed ({type(error).__name__})") from None


def _promote_one(label: str, client: HubClient) -> str:
    """Merge staging into main unless main already holds the staged head; return the main commit that holds it.

    A staging branch with the same files as `main` makes the Hub skip the empty commit, so nothing is found and the
    refusal below is raised: such a release has nothing new to promote."""
    with _by_type(label, "reading the staged head"):
        head = client.commit_id(STAGING_BRANCH)
        found = client.merge_commit_of(head)
    if not found:
        with _by_type(label, "the merge"):
            client.merge(STAGING_BRANCH, MAIN_BRANCH)
        with _by_type(label, "finding the merge commit"):
            found = client.merge_commit_of(head)
    if not found:
        raise PublishError(f"{label}: after the merge, main holds no commit for the staged head")
    return found


def _upload_if_different(label: str, client: HubClient, data: bytes) -> bool:
    """Upload `manifest.json` to main only when missing or different; return whether it uploaded."""
    with _by_type(label, "reading the manifest copy"):
        present = "manifest.json" in client.list_files(MAIN_BRANCH)
        if present:
            with tempfile.TemporaryDirectory(prefix="bible-ontology-copy-") as temp:
                dest = Path(temp) / "manifest.json"
                client.download(MAIN_BRANCH, "manifest.json", dest)
                if dest.read_bytes() == data:
                    return False
    with _by_type(label, "uploading the manifest copy"):
        client.upload(MAIN_BRANCH, "manifest.json", data)
    return True


def promote(data: dict, graph_client: HubClient, retrieval_client: HubClient | None, *, pins=None, notes=None) -> dict:
    """Promote the verified staging branches to `main` and publish the filled manifest copy (adr-036).

    Both repositories are verified before either is merged; any refusal raises `PublishError` listing the lines and
    changes nothing. Each revision is the `main` commit holding the staged head right after its merge (found again
    with `merge_commit_of` on a rerun), so it names the data and not the copy. The copy has `datasetRevision` (graph)
    and `retrieval.revision`; it is uploaded as `manifest.json` to `main` of each repository only where missing or
    different. A rerun merges and uploads only what is still missing. Returns
    `{"manifest": copy, "graph_revision": ..., "retrieval_revision": ...}`.
    """
    has_retrieval = bool(data.get("retrieval"))
    if has_retrieval and retrieval_client is None:
        raise PublishError("the manifest has a retrieval record but no retrieval client was given")
    lines = verify_staging(data, graph_client, retrieval_client, pins=pins, notes=notes)
    if lines:
        raise PublishError("staging is not verified, nothing was promoted:\n" + "\n".join(lines))
    graph_revision = _promote_one("graph", graph_client)
    retrieval_revision = _promote_one("retrieval", retrieval_client) if has_retrieval else None
    filled = copy.deepcopy(data)
    filled["datasetRevision"] = graph_revision
    if has_retrieval:
        filled["retrieval"]["revision"] = retrieval_revision
    check_release(filled)
    payload = _serialise(filled)
    _upload_if_different("graph", graph_client, payload)
    if has_retrieval:
        _upload_if_different("retrieval", retrieval_client, payload)
    return {"manifest": filled, "graph_revision": graph_revision, "retrieval_revision": retrieval_revision}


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
        """Copy every file of `source` into one commit on `target` titled `Promote staging <source head>`.

        `huggingface_hub` has no branch-to-branch merge (pull requests start from `refs/pr/N`, not from a branch), and a
        server-side copy works for LFS files only; so the files are downloaded and committed again in one atomic
        `create_commit`. The title carries the source head, which `merge_commit_of` searches for. Files of `target`
        that `source` lacks are deleted, except the repository's own README and `.gitattributes`; the staged
        `manifest.json` is not copied, because the filled copy is uploaded afterwards. NOT RUN against the Hub: only
        inspected offline.
        """
        from huggingface_hub import CommitOperationAdd, CommitOperationDelete

        head = self.commit_id(source)
        with tempfile.TemporaryDirectory(prefix="bible-ontology-promote-") as temp:
            operations = []
            staged = self.list_files(source)
            for path in staged:
                if path == "manifest.json":
                    continue
                if not _safe(path):
                    raise PublishError(
                        f"{self.repository}: the staged path {_shown(path)} is not a plain relative path"
                    )
                local = Path(temp) / "files" / path
                self.download(source, path, local)
                operations.append(CommitOperationAdd(path_in_repo=path, path_or_fileobj=str(local)))
            for path in self.list_files(target):
                if path not in staged and path not in TOLERATED_FILES:
                    operations.append(CommitOperationDelete(path_in_repo=path))
            self._api.create_commit(
                self.repository,
                operations,
                commit_message=f"{_PROMOTE_TITLE}{head}",
                repo_type="dataset",
                revision=target,
            )

    def commit_id(self, branch: str) -> str:
        return self._api.repo_info(self.repository, repo_type="dataset", revision=branch).sha

    def merge_commit_of(self, staging_commit: str) -> str:
        wanted = f"{_PROMOTE_TITLE}{staging_commit}"
        for commit in self._api.list_repo_commits(self.repository, repo_type="dataset", revision=MAIN_BRANCH):
            if commit.title == wanted:
                return commit.commit_id
        return ""


TOKEN_VARIABLE = "HF_TOKEN"


def _line(text: str) -> None:
    print(text, flush=True)


def main(argv=None, *, make_client=None, pins=None) -> int:
    """The publish command (adr-036): verify both staging branches; with `--promote`, promote them too.

    Without `--promote` nothing on the Hub changes (the dry run). The token comes only from the environment variable
    `HF_TOKEN`, never from an argument, and is never printed. `make_client(repository, token)` and `pins` are for tests.
    Returns 0 only when everything asked for succeeded.
    """
    parser = argparse.ArgumentParser(
        prog="bible_ontology.publish",
        description="Verify the staged files of the Hugging Face repositories against the release manifest "
        f"(dry run); with --promote, promote them to main. The token is read from ${TOKEN_VARIABLE}.",
    )
    parser.add_argument("--tag", required=True, help="the release tag; the manifest must record the same tag")
    parser.add_argument("--manifest", required=True, type=Path, help="the committed manifest, releases/<tag>.json")
    parser.add_argument("--promote", action="store_true", help="promote staging to main (without it: dry run)")
    parser.add_argument("--download", type=Path, help="keep the verified files in this folder (graph/, retrieval/)")
    parser.add_argument("--out", type=Path, help="with --promote, where the filled manifest copy is written")
    args = parser.parse_args(argv)

    token = os.environ.get(TOKEN_VARIABLE, "").strip()
    if not token:
        print(f"publish: the environment variable {TOKEN_VARIABLE} is not set", file=sys.stderr)
        return 2
    try:
        data = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"publish: the manifest cannot be read ({type(error).__name__})", file=sys.stderr)
        return 2
    if not isinstance(data, dict):
        print("publish: the manifest is not a JSON object", file=sys.stderr)
        return 2
    if data.get("tag") != args.tag:
        print(f"publish: the manifest records the tag {data.get('tag')!r}, not {args.tag!r}", file=sys.stderr)
        return 2

    make = make_client or (lambda repository, secret: HuggingFaceClient(repository, secret))
    graph_client = make(GRAPH_REPOSITORY, token)
    retrieval_client = make(RETRIEVAL_REPOSITORY, token) if data.get("retrieval") else None
    notes: list[str] = []
    _line(f"[publish] verifying the staging branches for {args.tag} (downloads every file, this takes a while)")
    try:
        if args.promote:
            _line("[publish] promoting: verify both repositories, then merge each staging branch into main")
            result = promote(data, graph_client, retrieval_client, pins=pins, notes=notes)
        else:
            lines = verify_staging(data, graph_client, retrieval_client, args.download, pins=pins, notes=notes)
            if lines:
                raise PublishError("staging is not verified:\n" + "\n".join(lines))
            result = None
    except PublishError as error:
        for note in notes:
            _line(f"note: {note}")
        print(f"publish: {error}", file=sys.stderr)
        return 1
    except ManifestError as error:
        print(f"publish: {' '.join(str(error).split())}", file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001 - a Hub or network error: its type only, the text may echo a token
        print(f"publish: a client call failed ({type(error).__name__})", file=sys.stderr)
        return 1
    for note in notes:
        _line(f"note: {note}")
    if result is None:
        _line("[publish] verified: dry run, nothing was changed")
        return 0
    out = args.out or Path("build") / f"release-{args.tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(_serialise(result["manifest"]))
    _line(f"[publish] promoted; graph revision {result['graph_revision']}")
    if result["retrieval_revision"]:
        _line(f"[publish] retrieval revision {result['retrieval_revision']}")
    _line(f"[publish] wrote the filled manifest to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
