"""TASK-041: bible_ontology is installed, so scripts run outside pytest (adr-016)."""

import subprocess
import sys
import tempfile
import unittest


class PackageTest(unittest.TestCase):
    def test_a_fresh_interpreter_imports_it(self):
        script = "from bible_ontology.passage import ontology_books; print(len(ontology_books()))"
        with tempfile.TemporaryDirectory() as elsewhere:
            # -I ignores PYTHONPATH and the current folder, so only an installed package is found
            run = subprocess.run(
                [sys.executable, "-I", "-c", script], cwd=elsewhere, capture_output=True, text=True, check=False
            )
        self.assertEqual(run.stdout.strip(), "66", run.stderr)


if __name__ == "__main__":
    unittest.main()
