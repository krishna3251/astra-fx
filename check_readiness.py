"""Review local handoff evidence without rendering or running third-party code."""
from pathlib import Path
import json
import sys


def present(item, key):
    value = item.get(key)
    return isinstance(value, str) and value.strip().lower() not in {"", "pending", "unknown", "todo", "n/a"}


def review(doc, root):
    problems = []
    if doc.get("scope_confirmed") is not True or not present(doc,"confirmation_note"):
        problems.append("Final list of required sounds and plugins is unconfirmed")
    for group in ("sound_effects", "plugins"):
        items = doc.get(group)
        if not isinstance(items, list) or not items:
            problems.append("Missing inventory for " + group)
            continue
        seen = set()
        for item in items:
            title = item.get("name", "")
            if not present(item, "name") or title.casefold() in seen:
                problems.append("Blank or repeated name in " + group)
                continue
            seen.add(title.casefold())
            if item.get("status") != "verified" or not present(item, "test_evidence"):
                problems.append(title + " needs verification and test evidence")
                continue
            if group == "sound_effects":
                path = Path(item.get("path",""))
                if not path.is_absolute():
                    path = root/path
                if not path.is_file() or not path.stat().st_size or not present(item, "source_or_permission"):
                    problems.append(title + " needs an audio file and its source or permission")
            else:
                kind = item.get("implementation")
                if kind not in ("native", "approved_equivalent") or not present(item, "version_and_host"):
                    problems.append(title + " needs an implementation, version and host")
                if kind == "approved_equivalent" and not present(item,"approval_note"):
                    problems.append(title + " needs explicit approval for the equivalent")
    return problems


if __name__ == "__main__":
    if len(sys.argv) > 2:
        sys.exit("Usage: python check_readiness.py [private-path-to-readiness.json]")
    try:
        if len(sys.argv) == 1:
            issues = ["No private inventory supplied. Synthetic development may continue."]
        else:
            record = Path(sys.argv[1]).resolve()
            issues = review(json.loads(record.read_text(encoding="utf-8-sig")), record.parent)
    except (ValueError, TypeError, AttributeError, OSError) as error:
        issues = ["Could not verify the handoff: " + str(error)]
    print("BLOCKED" if issues else "READY FOR REVIEW")
    for problem in issues:
        print("-", problem)
    print("Read-only check. No editing authorized or started.")
    sys.exit(1 if issues else 0)
