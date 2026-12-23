"""Tell CI whether a change touches only documents (adr-032).

Run ``python -m bible_ontology.ci_scope --base origin/master``. It prints ``docs_only=true`` when every file the
change touches is a document, and ``docs_only=false`` in every other case, including when there is no base to diff
against, so a doubt always runs the full test suite.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

# A document is a Markdown file anywhere, anything under .sdd/ or docs/, or config.yaml (rendered into the constitution).
_DOCUMENT = re.compile(r"(\.md|^config\.yaml|^\.sdd/.*|^docs/.*)$")


def is_docs_only(paths: list[str]) -> bool:
    return bool(paths) and all(_DOCUMENT.search(path) for path in paths)


def changed(root: Path, base: str) -> list[str] | None:
    result = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...HEAD"], cwd=root, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        return None
    return [line for line in result.stdout.splitlines() if line]


def main(argv=None, root: Path | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bible_ontology.ci_scope", description="Say whether a change is docs only.")
    parser.add_argument("--base", default=None, help="the pull request base to diff against")
    args = parser.parse_args(argv)
    paths = changed(root or Path.cwd(), args.base) if args.base else None
    print(f"docs_only={'true' if paths is not None and is_docs_only(paths) else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
