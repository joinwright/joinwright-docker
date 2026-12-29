"""The values that ``ENV``, ``ARG`` and ``LABEL`` set: how they're recorded, written and read.

One is a joinwright ``SetKey`` with a key like ``("build", "ENV", "PORT")``. The manifest records
it, so its shape can't change (decisions 0001, 0003 and 0009).
"""

import re
from pathlib import PurePosixPath

from joinwright import Operation
from joinwright.errors import PlanError
from joinwright.ops import SetKey

from joinwright_docker._dockerfile import is_dockerfile

__all__ = ["GLOBAL", "LAST", "ONLY", "check", "is_value", "key", "read", "write"]

# Docker refuses "@" in a stage's name, so these can't be one.
LAST = "@last"
GLOBAL = "@global"
ONLY = "@only"

_STAGE = re.compile(r"[A-Za-z][A-Za-z0-9_.-]*")
_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./-]*")
_BARE = re.compile(r"[A-Za-z0-9_./:@%+,=-]+")
_CONTROL = re.compile(r"[\x00-\x08\x0a-\x1f\x7f]")


def key(stage: str | None, keyword: str, name: str) -> tuple[str, str, str]:
    """The key of a value. Docker ignores the case of a stage's name, so the key has none."""
    return (stage.lower() if isinstance(stage, str) else stage or ONLY, keyword, name)


def is_value(op: Operation) -> bool:
    """Whether ``op`` sets an ``ENV``, ``ARG`` or ``LABEL`` in a Dockerfile."""
    return (
        isinstance(op, SetKey)
        and is_dockerfile(op.path)
        and len(op.keys) == 3
        and op.keys[1] in ("ENV", "ARG", "LABEL")
    )


def check(op: SetKey) -> None:
    """Check what can be checked without the file.

    Raises:
        PlanError: if the operation can't be right for any Dockerfile.
    """
    stage, keyword, name = op.keys
    where = f"{keyword} {name} in {op.path!r}"
    if not is_dockerfile(op.path):
        raise PlanError(f"{where}: the file has to be named Dockerfile or Dockerfile.*")
    if (suffix := PurePosixPath(op.path).suffix) in (".json", ".toml", ".yaml", ".yml"):
        raise PlanError(f"{where}: joinwright reads a file that ends in {suffix} as {suffix[1:]}")
    if stage == GLOBAL and keyword != "ARG":
        raise PlanError(f"{where}: only an ARG can be GLOBAL, above the first FROM")
    if stage not in (GLOBAL, LAST, ONLY) and not _STAGE.fullmatch(stage):
        raise PlanError(f"{where}: stage has to be a stage's name, LAST or GLOBAL, not {stage!r}")
    if keyword == "LABEL":
        if not _LABEL.fullmatch(name):
            raise PlanError(
                f"{where}: a label's name can only have letters, digits, '.', '-', '_' and '/',"
                f" not {name!r}"
            )
    elif not _VARIABLE.fullmatch(name):
        raise PlanError(
            f"{where}: the name has to be letters, digits and '_', not starting with a digit,"
            f" not {name!r}"
        )
    if not isinstance(op.value, str):
        raise PlanError(f"{where}: the value has to be a str, not {op.value!r}")
    if "$" in op.value:
        raise PlanError(f"{where}: the value can't have a '$' yet, as in {op.value!r}")
    if _CONTROL.search(op.value):
        raise PlanError(
            f"{where}: the value can't have line breaks or control characters, as in {op.value!r}"
        )


def write(value: str, escape: str, *, quoted: bool = False) -> str:
    """``value`` as a Dockerfile has it, with quotes if it needs them."""
    if _BARE.fullmatch(value) and not quoted:
        return value
    return '"' + re.sub(rf'["{re.escape(escape)}]', lambda m: escape + m[0], value) + '"'


def read(text: str, escape: str) -> str | None:
    """What Docker reads from a value; ``None`` if it has a variable.

    ``text`` has been parsed, so its quotes are complete.
    """
    e = re.escape(escape)
    result = ""
    token = re.compile(rf"""(?s)'([^']*)'|"((?:{e}["${e}]|[^"])*)"|{e}(.?)|(.)""")
    for single, double, escaped, plain in token.findall(text):
        if plain == "$" or "$" in re.sub(rf'{e}["${e}]', "", double):
            return None
        result += single + re.sub(rf'{e}(["${e}])', r"\1", double) + escaped + plain
    return result
