"""Print the committed Markdown for a Git checkout without reading private local files."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
FIRST = ("START-HERE.md", "AGENTS.md", "Astra-FX-Plan.md", "README.md")


def documents(root=ROOT):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root)

    revision = git("rev-parse", "HEAD").decode("ascii").strip()
    files = {}
    for item in git("ls-tree", "-rz", revision).split(b"\0"):
        if not item:
            continue
        meta, path = item.split(b"\t", 1)
        if not path.lower().endswith((b".md", b".markdown")):
            continue
        mode, _, oid = meta.split()
        if mode not in (b"100644", b"100755"):
            raise ValueError(f"Cannot read a non-regular Markdown entry {path!r}")
        files[path.decode("utf-8")] = oid.decode("ascii")
    order = [path for path in FIRST if path in files] + sorted(files.keys() - set(FIRST))
    return revision, [(path, git("cat-file", "blob", files[path]).decode("utf-8-sig"))
                      for path in order]


if __name__ == "__main__":
    try:
        sha, docs = documents()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Could not read committed context. Inspect the selected GitHub revision. {error}")
    if not docs:
        sys.exit("No committed Markdown found. Check the selected branch.")
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"Committed revision {sha} | {len(docs)} documents")
    for path, body in docs:
        print(f"\n--- {path} ---\n{body}")
