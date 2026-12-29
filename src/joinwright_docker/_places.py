"""Finds the stage an edit is for, and a line in it where something can be added."""

import re
from dataclasses import dataclass

from joinwright.errors import ConflictError

from joinwright_docker._dockerfile import Dockerfile, Instruction, Stage
from joinwright_docker._values import LAST, ONLY

__all__ = ["Regions", "find_stage", "line_after", "line_before"]

_MARKER = re.compile(r"#.*\b(BEGIN|END) joinwright:")


def find_stage(dockerfile: Dockerfile, name: str, where: str) -> Stage:
    """The stage with that name, or the one that ``LAST`` or no name means.

    Raises:
        ConflictError: listing the stages, if there isn't exactly one. It's a conflict so that a
            later run stops too, instead of taking the edit as removed by hand (decision 0004).
    """
    stages = dockerfile.stages
    if name == LAST or (name == ONLY and len(stages) == 1):
        return stages[-1]
    if name == ONLY:
        named = next((stage.name for stage in stages if stage.name), None)
        example = f'stage="{named.lower()}" or ' if named else ""
        raise ConflictError(
            f"{where}: the file has {len(stages)} stages, so the edit has to say which:"
            f" {_listed(stages)}",
            hint=f"In the generator, give {example}stage=LAST.",
        )
    found = [stage for stage in stages if (stage.name or "").lower() == name.lower()]
    if len(found) == 1:
        return found[0]
    if found:
        raise ConflictError(
            f"{where}: {len(found)} stages are named {name!r}: {_listed(stages)}",
            hint="Give them different names, and run again.",
        )
    are = "The only stage is" if len(stages) == 1 else "The stages are:"
    raise ConflictError(
        f"{where}: there's no stage {name!r}. {are} {_listed(stages)}",
        hint="If it was renamed, use its new name in the generator.",
    )


def _listed(stages: tuple[Stage, ...]) -> str:
    names = []
    for stage in stages:
        last = ", the last one" if len(stages) > 1 and stage is stages[-1] else ""
        names.append(f"{stage.name or 'unnamed'} (line {stage.instructions[0].line}{last})")
    return ", ".join(names)


@dataclass(frozen=True)
class Regions:
    """The regions that joinwright fills. It replaces their whole text, so edits stay out."""

    spans: tuple[tuple[int, float], ...]  # the lines of their markers. Infinite without an END

    @classmethod
    def of(cls, dockerfile: Dockerfile) -> "Regions":
        spans: list[tuple[int, float]] = []
        for number in dockerfile.comments:
            marker = _MARKER.match(dockerfile.lines[number - 1].strip("\ufeff\r\n\t "))
            is_open = spans and spans[-1][1] == float("inf")
            if marker and marker[1] == "BEGIN" and not is_open:
                spans.append((number, float("inf")))
            elif marker and marker[1] == "END" and is_open:
                spans[-1] = (spans[-1][0], number)
        return cls(tuple(spans))

    def around(self, line: int) -> tuple[int, float] | None:
        """The region that ``line`` is in."""
        return next((span for span in self.spans if span[0] <= line <= span[1]), None)


def line_after(dockerfile: Dockerfile, item: Instruction, where: str) -> int:
    """The line below ``item`` where another instruction can go.

    Raises:
        ConflictError: if there's none.
    """
    if item.continues:
        raise ConflictError(
            f"{where}: line {item.end_line} is the last one and ends in {dockerfile.escape!r}, so a"
            " line added after it would become part of it",
            hint=f"Remove the {dockerfile.escape!r} at the end, and run again.",
        )
    region = Regions.of(dockerfile).around(item.end_line)
    if region is None:
        return item.end_line + 1
    everything = [*dockerfile.global_args, *(i for s in dockerfile.stages for i in s.instructions)]
    if any(item.line < other.line < region[1] for other in everything) or region[1] == float("inf"):
        raise _in_region(item, where)
    return int(region[1]) + 1


def line_before(dockerfile: Dockerfile, item: Instruction, where: str) -> int:
    """The line of ``item``, where another instruction can go above it.

    Raises:
        ConflictError: if it's in a region.
    """
    if Regions.of(dockerfile).around(item.line):
        raise _in_region(item, where)
    return item.line


def _in_region(item: Instruction, where: str) -> ConflictError:
    return ConflictError(
        f"{where}: line {item.line} is in a region that joinwright fills, and what's added there"
        " would be lost",
        hint=f"Move the {item.keyword} on line {item.line} out of the region, and run again.",
    )
