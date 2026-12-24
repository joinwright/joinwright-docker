"""Run the commands in docs/showcase.md and fill in their output.

With --check, change nothing and fail if the page is out of date.
"""

import difflib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "docs" / "showcase.md"
EXAMPLE = re.compile(
    r"^<!-- run: (?P<command>.+?) -->\n(?:```console\n.*?^```\n)?", re.MULTILINE | re.DOTALL
)


def run(match: re.Match[str]) -> str:
    command = match["command"]
    done = subprocess.run(
        command, shell=True, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    output = done.stdout.rstrip("\n")
    lines = [f"$ {command}", *([output] if output else [])]
    if done.returncode:
        lines.append(f"[exit {done.returncode}]")
    body = "\n".join(lines)
    return f"<!-- run: {command} -->\n```console\n{body}\n```\n"


def main() -> int:
    old = PAGE.read_text(encoding="utf-8")
    new = EXAMPLE.sub(run, old)
    if new == old:
        return 0
    if "--check" in sys.argv[1:]:
        diff = difflib.unified_diff(old.splitlines(), new.splitlines(), "committed", "now", "", "")
        print("\n".join(diff))
        print("docs/showcase.md is out of date. Run: uv run python scripts/update_showcase.py")
        return 1
    PAGE.write_text(new, encoding="utf-8")
    print("Updated docs/showcase.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
