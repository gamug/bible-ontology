"""TASK-138: the base install never imports Strands; only navigator_strands.py may (runs without the group `agent`)."""

import ast
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "bible_ontology"


def strands_importers() -> tuple[list[str], list[str]]:
    """The modules (all but navigator_strands) that import strands, and every module scanned."""
    offenders, scanned = [], []
    for path in sorted(SRC.glob("*.py")):
        if path.name == "navigator_strands.py":
            continue
        scanned.append(path.stem)
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names.append(node.module)
            if any(name.split(".")[0] == "strands" for name in names):
                offenders.append(path.stem)
    return offenders, scanned


def test_no_module_but_navigator_strands_imports_strands():
    offenders, scanned = strands_importers()
    assert {"ask", "grag_agent", "navigator_tools"} <= set(scanned)
    assert offenders == []


def test_importing_the_normal_modules_does_not_load_strands():
    code = (
        "import sys, bible_ontology.ask, bible_ontology.grag_agent, bible_ontology.navigator_tools; "
        "sys.exit(any(m.split('.')[0] == 'strands' for m in sys.modules))"
    )
    done = subprocess.run([sys.executable, "-c", code], check=False, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr or "imports strands"
