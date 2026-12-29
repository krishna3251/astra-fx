"""Exercise repository discovery in a new session."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from context import documents


class RepositoryContext(unittest.TestCase):
    def test_revision_and_nested_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root).decode().strip()

            git("init", "-q")
            (root / "docs").mkdir()
            for path in ("docs/new guide.MD", "START-HERE.md", "README.md", "notes.markdown", "demo.py"):
                (root / path).write_text(path, encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Astra Test", "-c", "user.email=test@localhost",
                "-c", "commit.gpgSign=false", "commit", "-qm", "Fixture")
            (root / "local.md").write_text("untracked")
            (root / "README.md").write_text("uncommitted")
            sha, docs = documents(root)
            self.assertEqual(sha, git("rev-parse", "HEAD"))
            self.assertEqual(docs, [(p, p) for p in ("START-HERE.md", "README.md",
                                                     "docs/new guide.MD", "notes.markdown")])
