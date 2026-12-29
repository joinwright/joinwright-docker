"""Sets an ``ENV``, ``ARG`` or ``LABEL``, and takes it out again."""

from dataclasses import dataclass

from joinwright.errors import ConflictError
from joinwright.ops import SetKey

from joinwright_docker import _values
from joinwright_docker._dockerfile import Dockerfile, Instruction, Span, Stage, parse
from joinwright_docker._places import Regions, find_stage, line_after, line_before

__all__ = ["remove_value", "set_value", "show"]


@dataclass(frozen=True)
class _Found:
    """A place that sets the value."""

    item: Instruction
    span: Span
    text: str | None  # as written. None for an ARG without a default


def show(op: SetKey, escape: str = "\\") -> str:
    """The instruction that sets the value."""
    return f"{op.keys[1]} {op.keys[2]}={_values.write(str(op.value), escape)}"


def set_value(source: str, op: SetKey) -> str:
    """Return ``source`` with the value set.

    Raises:
        ConflictError: if it has another value, unless ``op.replace``, or there's no place for it.
    """
    dockerfile = parse(source, op.path)
    where = f"SetKey {op.path!r}"
    stage = _stage(dockerfile, op, where)
    items = stage.instructions if stage else dockerfile.global_args
    found = _find(items, op, dockerfile.escape, where)
    other = [one for one in found if _value(one, dockerfile) != op.value]
    if other:
        if not op.replace:
            raise _another_value(other[0], op, where)
        return _replaced(source, dockerfile, found, op, where)
    if found:
        return source
    if op.keys[1] == "ENV":
        _check_no_arg(items, op, dockerfile.escape, where)
    line = _new_line(dockerfile, stage, op, where)
    lines = source.split("\n")
    text = show(op, dockerfile.escape)
    if line == 1 and source.startswith("\ufeff"):  # it has to stay the first character
        text, lines[0] = f"\ufeff{text}", lines[0].removeprefix("\ufeff")
    lines.insert(line - 1, text)
    return "\n".join(lines)


def remove_value(source: str, op: SetKey) -> str:
    """Return ``source`` without the line that sets the value.

    Raises:
        ConflictError: with the reason, if it isn't on a line of its own.
    """
    dockerfile = parse(source, op.path)
    stage = _stage(dockerfile, op, f"SetKey {op.path!r}")
    items = stage.instructions if stage else dockerfile.global_args
    found = _find(items, op, dockerfile.escape, f"SetKey {op.path!r}")
    if len(found) != 1:
        raise ConflictError("it's set more than once")
    item = found[0].item
    if len(item.pairs) > 1:
        raise ConflictError("it shares a line with other values")
    if item.end_line > item.line or item.continues:
        raise ConflictError("it's on more than one line")
    if Regions.of(dockerfile).around(item.line):
        raise ConflictError("it's in a region that joinwright fills")
    lines = source.split("\n")
    gone = lines.pop(item.line - 1)
    if gone.startswith("\ufeff"):
        lines[0] = f"\ufeff{lines[0]}"
    return "\n".join(lines)


def _stage(dockerfile: Dockerfile, op: SetKey, where: str) -> Stage | None:
    """The stage that ``op`` is for; ``None`` for the part before the first ``FROM``."""
    if op.keys[0] == _values.GLOBAL:
        return None
    return find_stage(dockerfile, op.keys[0], where)


def _find(
    items: tuple[Instruction, ...], op: SetKey, escape: str, where: str, keyword: str | None = None
) -> list[_Found]:
    """The places among ``items`` that set the value.

    Raises:
        ConflictError: if one of them might, and it can't be known.
    """
    keyword = keyword or op.keys[1]
    found = []
    for item in items:
        if item.keyword != keyword:
            continue
        if not item.pairs and op.keys[2] in item.args:
            raise ConflictError(
                f"{where}: line {item.line} removes {op.keys[2]} with {item.flags[0]}",
                hint=f"Change line {item.line} of {op.path} by hand and run again.",
            )
        for (name, text), span in zip(item.pairs, item.spans, strict=True):
            plain = _values.read(name, escape)
            if plain is None:
                raise ConflictError(
                    f"{where}: line {item.line} has {name} as a name, so it can't be known whether"
                    f" it sets {op.keys[2]}",
                    hint=f"Write the name on line {item.line} of {op.path} without a variable.",
                )
            if plain == op.keys[2]:
                found.append(_Found(item, span, text))
    return found


def _value(found: _Found, dockerfile: Dockerfile) -> str | None:
    return None if found.text is None else _values.read(found.text, dockerfile.escape)


def _another_value(found: _Found, op: SetKey, where: str) -> ConflictError:
    line, (_, keyword, name) = found.item.line, op.keys
    if found.text is None:
        there = f"has {keyword} {name} without a default"
    else:
        there = f"already sets {name} to {found.text or '""'}"
    return ConflictError(
        f"{where}: line {line} {there}, not {_values.write(str(op.value), '\\')}, and joinwright"
        " won't change it",
        hint=f"Change line {line} of {op.path} by hand and run again.",
    )


def _replaced(
    source: str, dockerfile: Dockerfile, found: list[_Found], op: SetKey, where: str
) -> str:
    """``source`` with the new value in the place of the old one."""
    name = op.keys[2]
    if len(found) > 1:
        numbers = " and ".join(str(line) for line in sorted({one.item.line for one in found}))
        raise ConflictError(
            f"{where}: {name} is set {len(found)} times, on line {numbers}",
            hint=f"Keep one of them in {op.path}, and run again.",
        )
    (one,) = found
    by_hand = f"Change it in {op.path} by hand and run again."
    if one.span.end_line > one.span.line:
        raise ConflictError(
            f"{where}: the value of {name} is on lines {one.span.line} to {one.span.end_line}, and"
            " joinwright only changes one that's on one line",
            hint=by_hand,
        )
    if Regions.of(dockerfile).around(one.item.line):
        raise ConflictError(
            f"{where}: line {one.item.line} sets {name} in a region that joinwright fills",
            hint=by_hand,
        )
    quoted = one.text is not None and len(one.text) > 1 and one.text[0] == one.text[-1] == '"'
    text = _values.write(str(op.value), dockerfile.escape, quoted=quoted)
    if one.text is None:
        text = f"={text}"
    lines = source.split("\n")
    line = lines[one.span.line - 1]
    lines[one.span.line - 1] = line[: one.span.start] + text + line[one.span.end :]
    return "\n".join(lines)


def _check_no_arg(items: tuple[Instruction, ...], op: SetKey, escape: str, where: str) -> None:
    for arg in _find(items, op, escape, where, "ARG"):
        raise ConflictError(
            f"{where}: line {arg.item.line} declares {op.keys[2]} as a build argument, which ENV"
            " would override",
            hint=f"Set {op.keys[2]} in {op.path} by hand.",
        )


def _new_line(dockerfile: Dockerfile, stage: Stage | None, op: SetKey, where: str) -> int:
    """The number of the line that the new instruction becomes (decision 0006)."""
    if stage is None:
        if dockerfile.global_args:
            return line_after(dockerfile, dockerfile.global_args[-1], where)
        return line_before(dockerfile, dockerfile.stages[0].instructions[0], where)
    if op.keys[1] == "LABEL":
        return line_after(dockerfile, stage.instructions[-1], where)
    top = [stage.instructions[0]]
    for item in stage.instructions[1:]:
        if item.keyword not in ("ENV", "ARG"):
            break
        top.append(item)
    while True:
        try:
            return line_after(dockerfile, top.pop(), where)
        except ConflictError:  # it's in a region, and the one above it may not be
            if not top:
                raise
