"""Download the Dockerfiles in tests/dockerfiles, and store how BuildKit reads them.

To add one, add it to tests/dockerfiles/sources.json. This needs the network and Go; the tests need
neither. Only take files whose license lets us pass them on.
"""

import json
import shutil
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parents[1] / "tests" / "dockerfiles"
FILES = ROOT / "files"


def download(source: dict[str, str], path: str) -> None:
    url = f"https://raw.githubusercontent.com/{source['repo']}/{source['commit']}/{path}"
    target = FILES / source["repo"] / path
    target.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as response:
        target.write_bytes(response.read())


def main() -> None:
    sources = json.loads((ROOT / "sources.json").read_text())
    shutil.rmtree(FILES, ignore_errors=True)
    jobs = [(source, path) for source in sources for path in source["files"] + source["notices"]]
    with ThreadPoolExecutor(8) as pool:
        for _ in pool.map(download, *zip(*jobs, strict=True)):
            pass

    names = sorted(f"{source['repo']}/{path}" for source in sources for path in source["files"])
    result = subprocess.run(
        ["go", "run", "."],
        cwd=ROOT / "buildkit-answers",
        input="\n".join(str(FILES / name) for name in names),
        capture_output=True,
        text=True,
        check=True,
    )
    answers = json.loads(result.stdout)
    lines = [f"{json.dumps(name)}: {json.dumps(answers[str(FILES / name)])}" for name in names]
    (ROOT / "answers.json").write_text("{\n" + ",\n".join(lines) + "\n}\n")
    print(f"{len(names)} Dockerfiles from {len(sources)} repositories")


if __name__ == "__main__":
    main()
