"""Reads Dockerfiles: where each instruction starts and ends, and which stage it's in.

It follows BuildKit's parser, which Docker uses, and the tests compare the two. Nothing here changes
a file: an edit works on :attr:`Dockerfile.lines`, so the lines it doesn't touch stay as they were.

It isn't a linter. It refuses what would make an edit unsafe, and leaves the rest to Docker.
"""

import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import PurePosixPath

from joinwright.errors import ParseError

__all__ = ["Dockerfile", "Heredoc", "Instruction", "Span", "Stage", "is_dockerfile", "parse"]

_KEYWORDS = frozenset(
    {
        *("ADD", "ARG", "CMD", "COPY", "ENTRYPOINT", "ENV", "EXPOSE", "FROM", "HEALTHCHECK"),
        *("LABEL", "MAINTAINER", "ONBUILD", "RUN", "SHELL", "STOPSIGNAL", "USER", "VOLUME"),
        "WORKDIR",
    }
)
_NOT_IN_ONBUILD = frozenset({"FROM", "MAINTAINER", "ONBUILD"})
_HEREDOCS = frozenset({"ADD", "COPY", "RUN"})
_LISTS = frozenset({"ADD", "CMD", "COPY", "ENTRYPOINT", "HEALTHCHECK", "RUN", "SHELL", "VOLUME"})

# What Go calls a space. Python's str.isspace() has four more characters.
_SPACE = "\t\n\v\f\r \x85\xa0\u1680\u2028\u2029\u202f\u205f\u3000" + "".join(
    map(chr, range(0x2000, 0x200B))
)
_GAP = re.compile(r"[\t\v\f\r ]+")  # what separates a keyword or an old-style name from the rest
_DIRECTIVE = re.compile(rf"#[{_SPACE}]*([A-Za-z][A-Za-z0-9]*)[\t\f\r ]*=[\t\f\r ]*(.+?)[\t\f\r ]*")
_DIRECTIVES = frozenset({"check", "escape", "syntax"})
_STAGE_NAME = re.compile(r"[a-z][a-z0-9_.-]*")
_HEREDOC = re.compile(r"\d*<<(-?)[\t\n\f\r ]*([^<]+)")


@dataclass(frozen=True)
class Heredoc:
    """The text after an instruction, up to a line with only ``name``."""

    name: str
    line: int  # the first line after the instruction, or after the heredoc before this one
    end_line: int  # the line with the name


@dataclass(frozen=True)
class Span:
    """Where a value is in the file. Lines are counted from 1, and columns from 0."""

    line: int
    start: int
    end_line: int
    end: int  # after its last character


@dataclass(frozen=True)
class Instruction:
    """One instruction. Lines are counted from 1, and ``end_line`` is part of it."""

    keyword: str  # in capitals
    flags: tuple[str, ...]  # as written, such as "--from=build"
    args: str  # the rest, on one line, without comments
    line: int
    end_line: int  # with its heredocs
    heredocs: tuple[Heredoc, ...] = ()
    #: What an ``ENV``, ``LABEL`` or ``ARG`` sets, as written. An ``ARG`` may have no value.
    #: Empty for ``--unset``.
    pairs: tuple[tuple[str, str | None], ...] = ()
    #: Where the value of each pair is. Without one, it's empty, right after the name.
    spans: tuple[Span, ...] = ()
    #: Whether the file ends while it still continues, as with ``RUN a \\`` on the last line. A line
    #: added after it would become part of it.
    continues: bool = False


@dataclass(frozen=True)
class Stage:
    """A ``FROM`` and what belongs to it."""

    name: str | None  # as written. Docker ignores its case
    base: str
    instructions: tuple[Instruction, ...]  # FROM is the first


@dataclass(frozen=True)
class Dockerfile:
    """A Dockerfile that was read. ``str()`` gives back exactly what was read."""

    lines: tuple[str, ...]  # with their line endings
    comments: tuple[int, ...]  # their line numbers, also of those inside an instruction
    escape: str  # a backslash, unless a directive changes it to a backtick
    escape_line: int | None  # the line with that directive
    global_args: tuple[Instruction, ...]  # the ARGs before the first FROM
    stages: tuple[Stage, ...]  # at least one

    def __str__(self) -> str:
        return "".join(self.lines)


def is_dockerfile(path: str) -> bool:
    """Whether a file is named ``Dockerfile`` or ``Dockerfile.*``."""
    name = PurePosixPath(path).name
    # Dockerfile.dockerignore is what Docker ignores when it builds that Dockerfile.
    return name == "Dockerfile" or (
        name.startswith("Dockerfile.") and not name.endswith(".dockerignore")
    )


def parse(source: str, path: str) -> Dockerfile:
    """Read a Dockerfile.

    Raises:
        ParseError: naming ``path`` and the line, if it isn't valid.
    """
    return _Parser(source, path).parse()


class _Parser:
    def __init__(self, source: str, path: str) -> None:
        # Not splitlines(), which also splits where Docker doesn't, such as at a form feed.
        self.lines: tuple[str, ...] = tuple(re.findall(r"[^\n]*\n|[^\n]+", source))
        self.path = path
        self.comments: list[int] = []
        self.escape = "\\"
        self.escape_line: int | None = None
        self.next = 0  # the index in self.lines of the first line that isn't read yet

    def error(self, line: int, problem: str) -> ParseError:
        return ParseError(f"{self.path!r}, line {line}: {problem}")

    def parse(self) -> Dockerfile:
        self.read_directives()
        global_args: list[Instruction] = []
        stages: list[list[Instruction]] = []
        for item in self.instructions():
            if item.keyword == "FROM":
                stages.append([item])
            elif stages:
                stages[-1].append(item)
            elif item.keyword == "ARG":
                global_args.append(item)
            else:
                raise self.error(item.line, f"{item.keyword} comes before the first FROM")
        if not stages:
            raise ParseError(f"{self.path!r} has no FROM instruction")
        return Dockerfile(
            self.lines,
            tuple(self.comments),
            self.escape,
            self.escape_line,
            tuple(global_args),
            tuple(self.stage(items) for items in stages),
        )

    def text(self, index: int) -> str:
        line = self.lines[index].rstrip("\r\n")
        return line.removeprefix("\ufeff") if index == 0 else line

    def read_directives(self) -> None:
        """Read the comments at the top that mean something, such as ``# escape=```."""
        seen = set()
        for index in range(len(self.lines)):
            match = _DIRECTIVE.fullmatch(self.text(index).lstrip(_SPACE))
            if not match or (name := match[1].lower()) not in _DIRECTIVES:
                return
            if name in seen:
                raise self.error(index + 1, f"there can be only one {name} directive")
            seen.add(name)
            if name == "escape":
                if match[2] not in ("\\", "`"):
                    raise self.error(index + 1, f"escape has to be \\ or `, not {match[2]!r}")
                self.escape, self.escape_line = match[2], index + 1

    def instructions(self) -> Iterator[Instruction]:
        # An escape character at the end continues the line, unless there's another one before it.
        escape = re.escape(self.escape)
        continued = re.compile(rf"(?<!{escape}){escape}[ \t]*\Z")
        while self.next < len(self.lines):
            start = self.next
            text = self.text(start).lstrip(_SPACE)
            self.next += 1
            if text.startswith("#"):
                self.comments.append(self.next)
                continue
            if not text:
                continue
            raw = self.lines[start].rstrip("\r\n")
            pieces = [(0, start + 1, len(raw) - len(text))]  # what text is made of, for spans
            text, more = continued.subn("", text)
            while more and self.next < len(self.lines):
                part = self.text(self.next)
                self.next += 1
                if part.lstrip(_SPACE).startswith("#"):
                    self.comments.append(self.next)
                elif part.strip(_SPACE):  # Docker still allows empty lines here
                    pieces.append((len(text), self.next, 0))
                    part, more = continued.subn("", part)
                    text += part
            try:
                item = self.instruction(text, start + 1, continues=bool(more))
            except RecursionError:
                raise self.error(start + 1, "this is nested too deeply to read") from None
            yield replace(item, spans=_spans(item, len(text.rstrip(_SPACE)), pieces))

    def instruction(self, text: str, line: int, *, continues: bool) -> Instruction:
        if not text.strip(_SPACE):
            raise self.error(line, f"there's no instruction, only a '{self.escape}'")
        keyword, flags, args = self.split(text)
        inner, inner_args = keyword, args
        if keyword == "ONBUILD":
            inner, _, inner_args = self.split(args)
        if keyword not in _KEYWORDS:
            written = _GAP.split(text.strip(_SPACE), maxsplit=1)[0]
            raise self.error(line, f"{written!r} isn't a Dockerfile instruction")
        if keyword == "ONBUILD" and inner in _NOT_IN_ONBUILD:
            raise self.error(line, f"ONBUILD can't have {inner}")

        if inner == "HEALTHCHECK":  # its list comes after another word, CMD
            inner_args = "".join(re.split(f"[{_SPACE}]+", inner_args, maxsplit=1)[1:])
        items = _json_list(inner_args) if inner in _LISTS else None
        if items and not all(isinstance(item, str) for item in items):
            raise self.error(line, f"{inner} has a list with something that isn't a string")
        heredocs: tuple[Heredoc, ...] = ()
        if inner in _HEREDOCS and items is None and "<<" in text:
            heredocs = tuple(self.heredocs(text, line))
        return Instruction(
            keyword,
            flags,
            args,
            line,
            self.next,
            heredocs,
            self.pairs(keyword, flags, args, line),
            continues=continues,
        )

    def split(self, text: str) -> tuple[str, tuple[str, ...], str]:
        """The keyword, the flags and the rest of an instruction."""
        keyword, *others = _GAP.split(text.strip(_SPACE), maxsplit=1)
        rest = others[0].lstrip(_SPACE) if others else ""
        e = re.escape(self.escape)
        word = re.compile(
            rf"""(?:"(?:{e}.|[^"{e}])*(?:"|{e}?\Z)|'(?:{e}.|[^'{e}])*(?:'|{e}?\Z)|"""
            rf"""{e}.|[^{_SPACE}"'])+""",
            re.DOTALL,
        )
        flags = []
        while rest.startswith("--") and (match := word.match(rest)):
            rest = rest[match.end() :].lstrip(_SPACE)
            if match[0] == "--":
                break
            flags.append(match[0])
        return keyword.upper(), tuple(flags), rest.strip(_SPACE)

    def heredocs(self, text: str, line: int) -> Iterator[Heredoc]:
        try:
            words = _shell_words(text, "\\")  # whatever the escape directive says
        except _LexError:
            return  # Docker doesn't look for heredocs then
        for word in words:
            match = _HEREDOC.fullmatch(word)
            if not match or not (name := _unquote(match[2])):
                continue
            first = self.next
            while self.next < len(self.lines):
                end = self.lines[self.next].rstrip("\r\n")
                self.next += 1
                if (end.lstrip("\t") if match[1] else end) == name:
                    yield Heredoc(name, first + 1, self.next)
                    break
            else:
                raise self.error(line, f"the heredoc {name} has no line that ends it")

    def pairs(
        self, keyword: str, flags: tuple[str, ...], args: str, line: int
    ) -> tuple[tuple[str, str | None], ...]:
        if keyword == "ONBUILD":  # it's only for images built from this one, but has to be valid
            self.pairs(*self.split(args), line)
            return ()
        if keyword not in ("ARG", "ENV", "LABEL"):
            return ()
        words = self.words(args)
        if not words:
            raise self.error(line, f"{keyword} has no {_NOUNS[keyword]}")
        found: list[tuple[str, str | None]] = []
        if keyword != "ARG" and any(re.fullmatch("--unset(=true)?", flag, re.I) for flag in flags):
            return ()
        if keyword != "ARG" and "=" not in words[0]:  # the old form, ENV NAME the whole value
            name, *value = _GAP.split(args, maxsplit=1)
            if not value:
                raise self.error(line, f"{keyword} has {name!r} without a value")
            found.append((name, value[0]))
        else:
            for word in words:
                name, equals, rest = word.partition("=")
                if not equals and keyword != "ARG":
                    raise self.error(line, f"{keyword} has {word!r} without a '='")
                if not name:
                    raise self.error(line, f"{keyword} has {word!r} without a name")
                found.append((name, rest if equals else None))
        for name, text in found:
            try:
                _shell_words(name, self.escape)
                _shell_words(text or "", self.escape)
            except _LexError as exc:
                raise self.error(line, f"{keyword} {name} has {exc}") from None
        return tuple(found)

    def words(self, text: str) -> list[str]:
        """The words of an ``ENV``, ``LABEL`` or ``ARG``, with their quotes."""
        e = re.escape(self.escape)
        return re.findall(
            rf"""(?s:{e}.|"(?:{e}.|[^"{e}])*(?:"|{e}?\Z)|'[^']*(?:'|\Z)|[^{_SPACE}"'])+""", text
        )

    def stage(self, items: list[Instruction]) -> Stage:
        start = items[0]
        base, *others = _GAP.split(start.args)
        if not base or len(others) not in (0, 2) or (others and others[0].lower() != "as"):
            raise self.error(start.line, "FROM has to be like 'FROM image' or 'FROM image AS name'")
        name = others[1] if others else None
        if name is not None and not _STAGE_NAME.fullmatch(name.lower()):
            raise self.error(
                start.line,
                f"{name!r} can't be a stage's name. It has to start with a letter, and have only"
                " letters, digits, '-', '_' and '.'",
            )
        return Stage(name, base, tuple(items))


def _spans(item: Instruction, end: int, pieces: list[tuple[int, int, int]]) -> tuple[Span, ...]:
    """Where the values of ``item`` are, which is at ``end`` without the spaces after it."""

    def place(offset: int) -> tuple[int, int]:  # of the character at offset
        first, line, column = next(piece for piece in reversed(pieces) if piece[0] <= offset)
        return line, column + offset - first

    start = end - len(item.args)  # of the arguments
    done = 0  # how much of them has been looked at
    spans = []
    for name, value in item.pairs:
        rest = item.args[done:]
        done += len(rest) - len(rest.lstrip(_SPACE))
        written = name if value is None else f"{name}={value}"
        # In the old form, without a "=", the value is all the rest.
        done = done + len(written) if item.args.startswith(written, done) else len(item.args)
        # It starts after the character before it, since an empty value has none of its own.
        line, before = place(start + done - len(value or "") - 1)
        end_line, last = place(start + done - 1)
        spans.append(Span(line, before + 1, end_line, last + 1))
    return tuple(spans)


_NOUNS = {"ARG": "name", "ENV": "variable", "LABEL": "label"}


def _json_list(text: str) -> list[object] | None:
    if not text.startswith("["):
        return None
    try:
        found = json.loads(text, parse_int=_number, parse_float=_number, parse_constant=_number)
    except ValueError:
        return None  # Docker reads it as a shell command then
    return found if isinstance(found, list) else None


def _number(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):  # NaN and 1e999 aren't JSON for Docker
        raise ValueError(text)
    return number


# What follows is the part of BuildKit's shell lexer that decides where a word ends.


class _LexError(Exception):
    """The text ends inside quotes or braces, or has a ``${`` that Docker can't read."""


def _shell_words(text: str, escape: str) -> list[str]:
    """The words of a shell command, with their quotes and escapes.

    Raises:
        _LexError: if Docker can't read it.
    """
    words = [""]
    at = 0
    while at < len(text):
        end = _skip(text, at, escape)
        piece = text[at:end]
        if text[at] == "$":  # it can have spaces inside, and they count
            first, *others = re.split(f"[{_SPACE}]+", piece)
            words[-1] += first
            words += others
        elif piece in _SPACE:
            words.append("")
        else:
            words[-1] += piece
        at = end
    return [word for word in words if word]


def _skip(text: str, at: int, escape: str) -> int:
    """Where the character, quoted text, variable or ``<<`` that starts at ``at`` ends."""
    char = text[at]
    if char == "'":
        end = text.find("'", at + 1)
        if end < 0:
            raise _LexError("a ' without a second one")
        return end + 1
    if char == '"':
        at += 1
        while at < len(text) and text[at] != '"':
            if text[at] == "$":
                at = _skip_variable(text, at, escape)
            elif text[at] == escape and text[at + 1 : at + 2] in ('"', "$", escape):
                at += 2
            else:
                at += 1
        if at >= len(text):
            raise _LexError('a " without a second one')
        return at + 1
    if char == "$":
        return _skip_variable(text, at, escape)
    if text.startswith("<<", at):  # a heredoc's name can come after spaces
        return len(text) - len(text[at + 2 :].lstrip(" \t\r\n"))
    return min(at + 2, len(text)) if char == escape else at + 1


def _skip_variable(text: str, at: int, escape: str) -> int:
    if not text.startswith("${", at):
        return at + 2 if text[at + 1 : at + 2] in tuple("@*#?-$!0") else at + 1
    match = re.compile(r"\d+|[@*#?$!-]|\w+").match(text, at + 2)
    at = match.end() if match else at + 2
    kind = text[at : at + 1]
    if kind == "}" and match:
        return at + 1
    if kind == ":" and match and text[at + 1 : at + 2] not in ("", "#", "%"):
        return _skip_to("}", text, at + 2, escape)
    if kind and kind in "+-?#%":
        return _skip_to("}", text, at + 1, escape)
    if kind == "/":
        at += 2 if text.startswith("//", at) else 1
        return _skip_to("}", text, _skip_to("/", text, at, escape), escape)
    raise _LexError("a ${ that Docker can't read")


def _skip_to(stop: str, text: str, at: int, escape: str) -> int:
    while at < len(text):
        if text[at] == stop:
            return at + 1
        at = _skip(text, at, escape)
    raise _LexError("a ${ without a }")


def _unquote(text: str) -> str:
    """A heredoc's name without its quotes and escapes."""

    def plain(match: re.Match[str]) -> str:
        single, double, escaped = match.groups()
        if double is not None:
            return re.sub(r'\\(["$\\])', r"\1", double)
        return single if single is not None else escaped or ""

    return re.sub(r"""(?s)'([^']*)'|"((?:\\.|[^"\\])*)"|\\(.?)""", plain, text)
