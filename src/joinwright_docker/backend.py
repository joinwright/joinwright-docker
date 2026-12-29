"""The edit backend that joinwright loads from the ``joinwright.backends`` entry point group."""

from joinwright import Operation
from joinwright.errors import ConflictError, UnsupportedOperationError
from joinwright.ops import SetKey

from joinwright_docker._dockerfile import is_dockerfile, parse
from joinwright_docker._set import remove_value, set_value, show
from joinwright_docker._values import GLOBAL, LAST, ONLY, check, is_value

__all__ = ["DockerfileBackend"]

_PLACES = {
    GLOBAL: "above the first FROM",
    LAST: "in the last stage",
    ONLY: "in the only stage",
}


class DockerfileBackend:
    """Applies this package's operations to files named ``Dockerfile`` or ``Dockerfile.*``.

    joinwright picks backends by extension, and ``Dockerfile`` has none, so this one is asked about
    every file and checks the name itself. It has no ``equivalent()``: joinwright calls that
    without a path, so it would answer for other files too.
    """

    name = "dockerfile"
    extensions = ("*",)

    def supports(self, op: Operation) -> bool:
        """Whether ``op`` is one that :mod:`joinwright_docker.ops` makes, on a Dockerfile."""
        return is_value(op)

    def describe(self, op: Operation) -> str | None:
        """The instruction ``op`` writes, for messages and ``joinwright status``."""
        return show(op) if isinstance(op, SetKey) and is_value(op) else None

    def identity(self, op: Operation) -> str | None:
        """What stays the same when a generator changes the value, so it's updated in place."""
        if not isinstance(op, SetKey) or not is_value(op):
            return None
        stage, keyword, name = op.keys
        return f"{keyword} {name} {_PLACES.get(stage, f'in stage {stage!r}')}"

    def validate(self, source: str, path: str) -> None:
        """Check that ``source`` parses.

        Raises:
            ParseError: naming ``path`` and the line, if it doesn't.
        """
        if is_dockerfile(path):
            parse(source, path)

    def apply(self, source: str, op: Operation) -> str:
        """Return ``source`` with ``op`` applied.

        Raises:
            ConflictError: if there's another value, or no clear place for this one.
            PlanError: if the operation can't be right for any Dockerfile.
            ParseError: if the Dockerfile isn't valid.
        """
        if isinstance(op, SetKey) and is_value(op):
            check(op)
            return set_value(source, op)
        if isinstance(op, SetKey) and is_value(SetKey(op.path, op.keys[:3], "")):
            # joinwright asks this about a value it's about to replace.
            raise ConflictError(f"SetKey {op.path!r}: {op.keys[2]} is a value, without keys in it")
        raise UnsupportedOperationError(
            f"{type(op).__name__} {op.path!r}: the {self.name} backend can't apply it"
        )

    def remove(self, source: str, op: Operation) -> str:
        """Return ``source`` without what ``op`` put there, for ``joinwright prune``.

        Raises:
            ConflictError: with the reason, if it has to stay.
        """
        assert isinstance(op, SetKey)  # apply() was asked first
        return remove_value(source, op)
