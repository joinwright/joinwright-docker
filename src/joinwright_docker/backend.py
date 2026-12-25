"""The edit backend that joinwright loads from the ``joinwright.backends`` entry point group."""

import contextlib
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from joinwright import Operation
from joinwright.errors import ConflictError, ParseError, UnsupportedOperationError

from joinwright_docker.experimental import SetEnv

__all__ = ["DockerfileBackend"]

_INSTRUCTIONS = frozenset(
    {
        *("ADD", "ARG", "CMD", "COPY", "ENTRYPOINT", "ENV", "EXPOSE", "FROM", "HEALTHCHECK"),
        *("LABEL", "MAINTAINER", "ONBUILD", "RUN", "SHELL", "STOPSIGNAL", "USER", "VOLUME"),
        "WORKDIR",
    }
)
_HEREDOCS = frozenset({"ADD", "COPY", "ONBUILD", "RUN"})  # the instructions that can have one
_ESCAPE = re.compile(r"#\s*escape\s*=", re.IGNORECASE)
_MARKER = re.compile(r"#.*\b(BEGIN|END) joinwright:")
_WORD = re.compile(r"""(?:[^\s"'\\]|\\.|"(?:[^"\\]|\\.)*"|'[^']*')+""")
_QUOTED = re.compile(r""""([^"]*)"|'([^']*)'""")
_BARE = re.compile(r"[A-Za-z0-9_./:@%+,=-]+")


class DockerfileBackend:
    """Applies this package's operations to files named ``Dockerfile`` or ``Dockerfile.*``.

    joinwright picks backends by extension, and ``Dockerfile`` has none, so this one is asked about
    every file and checks the name itself. It has no ``equivalent()``: joinwright calls that
    without a path, so it would answer for other files too.
    """

    name = "dockerfile"
    extensions = ("*",)

    def supports(self, op: Operation) -> bool:
        """Whether ``op`` is one of this package's, on a Dockerfile."""
        return _is_dockerfile(op.path) and isinstance(op, SetEnv)

    def describe(self, op: Operation) -> str | None:
        """The instruction ``op`` writes, for messages and ``joinwright status``."""
        return _env_line(op) if isinstance(op, SetEnv) else None

    def validate(self, source: str, path: str) -> None:
        """Check that ``source`` parses, as far as this version can read it.

        Raises:
            ParseError: naming ``path`` and the line, if it doesn't.
        """
        if not _is_dockerfile(path):
            return
        # What's too complex isn't known to be wrong, and apply() says why it can't be edited.
        with contextlib.suppress(_TooComplexError):
            _read(source, path)

    def apply(self, source: str, op: Operation) -> str:
        """Return ``source`` with ``op`` applied.

        Raises:
            ConflictError: if the variable has another value.
            UnsupportedOperationError: if the Dockerfile has something this version can't read,
                or it isn't for this backend.
            ParseError: if the Dockerfile isn't valid.
        """
        if not isinstance(op, SetEnv) or not self.supports(op):
            raise UnsupportedOperationError(
                f"{type(op).__name__} {op.path!r}: the {self.name} backend can't apply it"
            )
        where = f"SetEnv {op.path!r}"
        try:
            instructions = _read(source, op.path)
            start = next(i for i, item in enumerate(instructions) if item.keyword == "FROM")
            stage = instructions[start:]
            there = _is_set(stage, op, where)
        except _TooComplexError as exc:
            raise UnsupportedOperationError(
                f"{where}: {exc}, which SetEnv can't edit yet",
                hint=f"Generators that use SetEnv can't change {op.path} while that line is like"
                " this.",
            ) from exc
        if there:
            return source
        lines = source.split("\n")
        lines.insert(stage[0].line, _env_line(op))
        return "\n".join(lines)


class _TooComplexError(Exception):
    """The Dockerfile has something that this version can't read. The message says where."""


@dataclass(frozen=True)
class _Instruction:
    line: int  # counted from 1
    keyword: str  # in capitals
    rest: str


def _is_dockerfile(path: str) -> bool:
    name = PurePosixPath(path).name
    # Dockerfile.dockerignore is what Docker ignores when it builds that Dockerfile.
    return name == "Dockerfile" or (
        name.startswith("Dockerfile.") and not name.endswith(".dockerignore")
    )


def _read(source: str, path: str) -> list[_Instruction]:
    """The instructions of a Dockerfile with one stage, each on a line of its own.

    Raises:
        ParseError: if it isn't a valid Dockerfile.
        _TooComplexError: if it has more stages, or anything that spans lines.
    """
    found: list[_Instruction] = []
    in_region = has_from = False
    # Not splitlines(), which also splits where Docker doesn't, such as at a form feed.
    for number, raw in enumerate(source.removeprefix("\ufeff").split("\n"), start=1):
        line = raw.strip()
        if line.startswith("#"):
            if not found and _ESCAPE.match(line):
                raise _TooComplexError(f"line {number} changes the escape character")
            if marker := _MARKER.match(line):
                in_region = marker[1] == "BEGIN"
            continue
        if not line:
            continue
        keyword, _, rest = line.replace("\t", " ").partition(" ")
        keyword = keyword.upper()
        if keyword not in _INSTRUCTIONS:
            raise ParseError(f"{path!r}, line {number}: {keyword!r} isn't a Dockerfile instruction")
        if line.endswith("\\"):
            raise _TooComplexError(f"line {number} continues on the next line")
        if keyword in _HEREDOCS and "<<" in rest:
            raise _TooComplexError(f"line {number} may start a heredoc")
        if keyword == "FROM":
            if has_from:
                raise _TooComplexError(f"line {number} starts a second stage")
            if in_region:  # what's added after it would belong to the region
                raise _TooComplexError(f"line {number} has FROM in a joinwright region")
            has_from = True
        elif not has_from and keyword != "ARG":
            raise ParseError(f"{path!r}, line {number}: {keyword} comes before the first FROM")
        item = _Instruction(number, keyword, line[len(keyword) :].strip())
        if keyword == "ENV":
            _env(item, path)  # Docker refuses the whole file if one is invalid
        found.append(item)
    if not has_from:
        raise ParseError(f"{path!r} has no FROM instruction")
    return found


def _is_set(stage: list[_Instruction], op: SetEnv, where: str) -> bool:
    """Whether the stage sets the variable to the operation's value.

    Raises:
        ConflictError: if it has another value anywhere in the stage, or is a build argument.
    """
    there = False
    for item in stage:
        if item.keyword == "ENV":
            for name, value in _env(item, op.path):
                if name != op.name:
                    continue
                if _literal(value) != op.value:
                    raise ConflictError(
                        f"{where}: line {item.line} already sets {name} to {value or '""'}, not"
                        f" {_quoted(op.value)}, and joinwright won't change it",
                        hint=f"Change line {item.line} of {op.path} by hand and run again.",
                    )
                there = True
    for item in stage:
        if item.keyword == "ARG" and not there:
            names = [word.partition("=")[0] for word in _words(item)]
            if op.name in names:  # ENV would win over --build-arg
                raise ConflictError(
                    f"{where}: line {item.line} declares {op.name} as a build argument, which"
                    " ENV would override",
                    hint=f"Set {op.name} in {op.path} by hand.",
                )
    return there


def _env(item: _Instruction, path: str) -> list[tuple[str, str]]:
    """The names and values an ``ENV`` sets, as they're written.

    Raises:
        ParseError: if Docker would refuse it.
        _TooComplexError: if a name has quotes, escapes or variables.
    """
    where = f"{path!r}, line {item.line}: ENV"
    if not item.rest:
        raise ParseError(f"{where} has no variable")
    first, *others = item.rest.split(maxsplit=1)
    if "=" not in first:  # the old form, ENV NAME the whole value
        if not others:
            raise ParseError(f"{where} has {first!r} without a value")
        pairs = [(first, others[0])]
    else:
        pairs = []
        for word in _words(item):
            name, equals, value = word.partition("=")
            if not equals:
                raise ParseError(f"{where} has {word!r} without a '='")
            if not name:
                raise ParseError(f"{where} has {word!r} without a name")
            pairs.append((name, value))
    if any(char in name for name, _ in pairs for char in "$\"'\\"):
        raise _TooComplexError(f"line {item.line} has an ENV whose names aren't plain")
    return pairs


def _words(item: _Instruction) -> list[str]:
    if _WORD.sub("", item.rest).strip():
        raise _TooComplexError(f"line {item.line} has quotes that don't match")
    return _WORD.findall(item.rest)


def _literal(value: str) -> str | None:
    """The value without its quotes; ``None`` if it has variables or escapes."""
    if "$" in value or "\\" in value:
        return None
    return _QUOTED.sub(lambda match: match[1] or match[2] or "", value)


def _env_line(op: SetEnv) -> str:
    return f"ENV {op.name}={_quoted(op.value)}"


def _quoted(value: str) -> str:
    return value if _BARE.fullmatch(value) else f'"{value}"'
