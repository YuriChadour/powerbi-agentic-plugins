"""Print manual steps after declined or unavailable Azure DevOps setup."""
from __future__ import annotations

import argparse
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Show manual Azure DevOps setup and recovery steps without writes")
    parser.add_argument("--reason", choices=("declined", "unavailable"), required=True)
    args = parser.parse_args()
    guide = Path(__file__).resolve().parents[1] / "assets" / "azure-devops-manual.md"
    try:
        content = guide.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        parser.exit(1, "Manual recovery guide is unavailable in the installed skill.\n")
    print("Reason: " + args.reason + "\n")
    print(content, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
