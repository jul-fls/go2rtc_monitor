"""Set real publication metadata without any remote mutation."""

import argparse
import json
import re
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--codeowner", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repository):
        parser.error("Repository must be owner/name")
    owner = args.codeowner.removeprefix("@")
    if not re.fullmatch(r"[A-Za-z0-9-]+", owner):
        parser.error("Code owner must be a GitHub username")
    path = Path(__file__).resolve().parents[1] / "custom_components/go2rtc_monitor/manifest.json"
    manifest = json.loads(path.read_text())
    manifest["documentation"] = f"https://github.com/{args.repository}"
    manifest["issue_tracker"] = f"https://github.com/{args.repository}/issues"
    manifest["codeowners"] = [f"@{owner}"]
    ordered = {key: manifest[key] for key in ("domain", "name")}
    ordered.update({key: manifest[key] for key in sorted(manifest) if key not in ordered})
    path.write_text(json.dumps(ordered, indent=2) + "\n")


if __name__ == "__main__":
    main()
