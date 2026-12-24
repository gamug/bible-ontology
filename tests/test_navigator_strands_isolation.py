"""TASK-138: the base install never imports Strands; only navigator_strands.py may (runs without the group `agent`)."""

import re
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "bible_ontology"
MODULES = ("ask", "grag_agent", "navigator_tools", "disambiguate", "text_search", "graph_store")


def test_the_normal_modules_do_not_import_strands():
    for module in MODULES:
        code = f"import sys, bible_ontology.{module}; sys.exit(any(m.split('.')[0] == 'strands' for m in sys.modules))"
        done = subprocess.run([sys.executable, "-c", code], check=False, capture_output=True, text=True)
        assert done.returncode == 0, f"{module}: {done.stderr or 'imports strands'}"


def test_only_navigator_strands_names_strands_in_an_import():
    pattern = re.compile(r"^\s*(import|from)\s+strands\b", re.MULTILINE)
    offenders = [
        p.name for p in SRC.glob("*.py") if p.name != "navigator_strands.py" and pattern.search(p.read_text("utf-8"))
    ]
    assert offenders == []
