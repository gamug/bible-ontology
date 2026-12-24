"""TASK-138: the base install never imports Strands; only navigator_strands.py may (runs without the group `agent`)."""

import ast
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "bible_ontology"


def imports_strands(source: str) -> bool:
    """True when the source imports strands by a statement, importlib.import_module or __import__ (string literal)."""
    for node in ast.walk(ast.parse(source)):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.append(node.module)
        if isinstance(node, ast.Call):
            callee = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if callee in {"import_module", "__import__"} and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    names.append(first.value)
        if any(name.split(".")[0] == "strands" for name in names):
            return True
    return False


def strands_importers(root: Path = SRC) -> tuple[list[str], list[str]]:
    """The modules (all but navigator_strands.py) that import strands, and every module scanned, at any depth."""
    offenders, scanned = [], []
    for path in sorted(root.rglob("*.py")):
        if path.name == "navigator_strands.py":
            continue
        name = path.relative_to(root).with_suffix("").as_posix()
        scanned.append(name)
        if imports_strands(path.read_text("utf-8")):
            offenders.append(name)
    return offenders, scanned


def test_the_scan_finds_nested_modules_and_dynamic_imports(tmp_path):
    (tmp_path / "pkg" / "deep").mkdir(parents=True)
    (tmp_path / "plain.py").write_text("import json\n", encoding="utf-8")
    (tmp_path / "pkg" / "deep" / "a.py").write_text("from strands.models import Model\n", encoding="utf-8")
    (tmp_path / "pkg" / "b.py").write_text("import importlib\nimportlib.import_module('strands.tools')\n", "utf-8")
    (tmp_path / "pkg" / "c.py").write_text("m = __import__('strands')\n", encoding="utf-8")
    (tmp_path / "navigator_strands.py").write_text("import strands\n", encoding="utf-8")
    offenders, scanned = strands_importers(tmp_path)
    assert offenders == ["pkg/b", "pkg/c", "pkg/deep/a"]
    assert "plain" in scanned and "navigator_strands" not in scanned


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
