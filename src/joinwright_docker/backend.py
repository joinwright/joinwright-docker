"""The edit backend that joinwright loads from the ``joinwright.backends`` entry point group."""

import re
from pathlib import PurePosixPath

from joinwright import Operation
from joinwright.errors import ConflictError, UnsupportedOperationError

from joinwright_docker._dockerfile import Dockerfile, Stage, parse
from joinwright_docker.experimental import SetEnv

__all__ = ["DockerfileBackend"]

_MARKER = re.compile(r"#.*\b(BEGIN|END) joinwright:")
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
        """Check that ``source`` parses.

        Raises:
            ParseError: naming ``path`` and the line, if it doesn't.
        """
        if _is_dockerfile(path):
            parse(source, path)

    def apply(self, source: str, op: Operation) -> str:
        """Return ``source`` with ``op`` applied.

        Raises:
            ConflictError: if the variable has another value.
            UnsupportedOperationError: if the Dockerfile has something SetEnv can't edit,
                or it isn't for this backend.
            ParseError: if the Dockerfile isn't valid.
        """
        if not isinstance(op, SetEnv) or not self.supports(op):
            raise UnsupportedOperationError(
                f"{type(op).__name__} {op.path!r}: the {self.name} backend can't apply it"
            )
        where = f"SetEnv {op.path!r}"
        try:
            stage = _only_stage(parse(source, op.path))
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
        lines.insert(stage.instructions[0].line, _env_line(op))
        return "\n".join(lines)


class _TooComplexError(Exception):
    """The Dockerfile has something that SetEnv can't edit. The message says where."""


def _is_dockerfile(path: str) -> bool:
    name = PurePosixPath(path).name
    # Dockerfile.dockerignore is what Docker ignores when it builds that Dockerfile.
    return name == "Dockerfile" or (
        name.startswith("Dockerfile.") and not name.endswith(".dockerignore")
    )


def _only_stage(dockerfile: Dockerfile) -> Stage:
    """The stage of a Dockerfile that's simple enough for ``SetEnv``.

    Raises:
        _TooComplexError: if it has more stages, or anything that spans lines.
    """
    if dockerfile.escape_line:
        raise _TooComplexError(f"line {dockerfile.escape_line} changes the escape character")
    stage, *others = dockerfile.stages
    if others:
        raise _TooComplexError(f"line {others[0].instructions[0].line} starts a second stage")
    for item in (*dockerfile.global_args, *stage.instructions):
        if item.heredocs:
            raise _TooComplexError(f"line {item.line} starts a heredoc")
        if item.end_line > item.line or item.continues:
            raise _TooComplexError(f"line {item.line} continues on the next line")
        if item.keyword == "ENV" and item.flags:
            raise _TooComplexError(f"line {item.line} has an ENV with {item.flags[0]}")
        if item.keyword == "ENV" and any(c in name for name, _ in item.pairs for c in "$\"'\\"):
            raise _TooComplexError(f"line {item.line} has an ENV whose names aren't plain")
    start = stage.instructions[0].line
    before = [
        dockerfile.lines[n - 1].strip("\ufeff\r\n\t ") for n in dockerfile.comments if n < start
    ]
    markers = [marker[1] for line in before if (marker := _MARKER.match(line))]
    if markers and markers[-1] == "BEGIN":
        # What's added after it would belong to the region.
        raise _TooComplexError(f"line {start} has FROM in a joinwright region")
    return stage


def _is_set(stage: Stage, op: SetEnv, where: str) -> bool:
    """Whether the stage sets the variable to the operation's value.

    Raises:
        ConflictError: if it has another value anywhere in the stage, or is a build argument.
    """
    there = False
    for item in stage.instructions:
        if item.keyword == "ENV":
            for name, value in item.pairs:
                if name != op.name:
                    continue
                if _literal(value or "") != op.value:
                    raise ConflictError(
                        f"{where}: line {item.line} already sets {name} to {value or '""'}, not"
                        f" {_quoted(op.value)}, and joinwright won't change it",
                        hint=f"Change line {item.line} of {op.path} by hand and run again.",
                    )
                there = True
    for item in stage.instructions:
        if item.keyword == "ARG" and not there and op.name in dict(item.pairs):
            raise ConflictError(  # ENV would win over --build-arg
                f"{where}: line {item.line} declares {op.name} as a build argument, which"
                " ENV would override",
                hint=f"Set {op.name} in {op.path} by hand.",
            )
    return there


def _literal(value: str) -> str | None:
    """The value without its quotes; ``None`` if it has variables or escapes."""
    if "$" in value or "\\" in value:
        return None
    return _QUOTED.sub(lambda match: match[1] or match[2] or "", value)


def _env_line(op: SetEnv) -> str:
    return f"ENV {op.name}={_quoted(op.value)}"


def _quoted(value: str) -> str:
    return value if _BARE.fullmatch(value) else f'"{value}"'
