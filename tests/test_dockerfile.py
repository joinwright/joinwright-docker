"""Reading Dockerfiles, compared with how BuildKit reads them."""

import dataclasses
import json
import re
from pathlib import Path
from typing import Any

import pytest
from joinwright.errors import ParseError

from joinwright_docker._dockerfile import Dockerfile, Instruction, parse

COLLECTED = Path(__file__).parent / "dockerfiles"
ANSWERS: dict[str, dict[str, Any]] = json.loads((COLLECTED / "answers.json").read_text())
SOURCES: list[dict[str, Any]] = json.loads((COLLECTED / "sources.json").read_text())

# BuildKit refuses these because of flags or missing arguments, which we leave to Docker.
LENIENT = {f"testfiles/{name}/Dockerfile" for name in ("flags", "health", "unset")}


def read(source: str) -> Dockerfile:
    result = parse(source, "Dockerfile")
    assert str(result) == source
    return result


def every_instruction(dockerfile: Dockerfile) -> list[Instruction]:
    stages = [item for stage in dockerfile.stages for item in stage.instructions]
    return [*dockerfile.global_args, *stages]


def shape(dockerfile: Dockerfile) -> list[list[object]]:
    """The instructions, in the form that answers.json has."""
    return [
        [item.keyword, item.line, item.end_line, [heredoc.name for heredoc in item.heredocs]]
        for item in every_instruction(dockerfile)
    ]


def last(source: str) -> Instruction:
    return every_instruction(read(source))[-1]


@pytest.mark.parametrize("name", ANSWERS)
def test_reads_collected_files_as_buildkit_does(name: str) -> None:
    source = (COLLECTED / "files" / name).read_bytes().decode()
    answer = ANSWERS[name]
    if "error" in answer and not name.endswith(tuple(LENIENT)):
        with pytest.raises(ParseError, match=r"line \d+: |has no FROM"):
            parse(source, name)
        return

    result = read(source)
    if "error" not in answer:
        assert shape(result) == answer["instructions"]
        assert [(stage.name or "").lower() for stage in result.stages] == answer["stages"]
    # What isn't in an instruction is a comment or blank, so nothing was skipped.
    inside = {n for item in every_instruction(result) for n in range(item.line, item.end_line + 1)}
    for number, line in enumerate(result.lines, start=1):
        if number not in inside:
            assert not line.strip() or number in result.comments


def test_the_collected_files_have_a_source_and_a_license() -> None:
    names = [f"{source['repo']}/{path}" for source in SOURCES for path in source["files"]]
    listed = set(names)
    assert len(names) == len(listed)  # two commits of one file would overwrite each other
    notices = {f"{source['repo']}/{path}" for source in SOURCES for path in source["notices"]}
    files = COLLECTED / "files"
    on_disk = {path.relative_to(files).as_posix() for path in files.rglob("*") if path.is_file()}
    assert listed == set(ANSWERS)
    assert on_disk == listed | notices
    for source in SOURCES:
        assert re.fullmatch("[0-9a-f]{40}", source["commit"])
        # The text of Apache-2.0 is there once, and CC0 doesn't ask for anything.
        assert source["notices"] or source["license"] in ("Apache-2.0", "CC0-1.0")


# Each of these was compared with BuildKit 0.35.2 when it was added.
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        # Continuations: with a comment and a blank line in between, and at the end of the file.
        ("FROM a\nRUN b \\\n # c \\\n\n  d\nRUN e\n", [["RUN", 2, 5, []], ["RUN", 6, 6, []]]),
        ("FROM a\nRUN b \\  \n  c", [["RUN", 2, 3, []]]),
        ("FROM a\nRUN b \\\n", [["RUN", 2, 2, []]]),
        ("FROM a\nRUN b \\\n# c\n", [["RUN", 2, 3, []]]),
        ("FROM a\n\\\nRUN b\n", [["RUN", 2, 3, []]]),
        # Two escape characters aren't a continuation.
        ("FROM a\nRUN b \\\\\nRUN c\n", [["RUN", 2, 2, []], ["RUN", 3, 3, []]]),
        ("FROM a\r\nRUN b \\\r\n  c\r\nRUN d\r\n", [["RUN", 2, 3, []], ["RUN", 4, 4, []]]),
        ("\ufeffFROM a\nrun\tb\n", [["RUN", 2, 2, []]]),
        # Only \n ends a line.
        ("FROM a\nRUN b\x0cRUN c\u2028RUN d\rRUN e\n", [["RUN", 2, 2, []]]),
        # The escape directive has to come first.
        ("# escape=`\nFROM a\nRUN b \\\nRUN c `\n d\n", [["RUN", 3, 3, []], ["RUN", 4, 5, []]]),
        ("#syntax=x\n # Escape = `\nFROM a\nRUN b `\n c\n", [["RUN", 4, 5, []]]),
        (
            "# a comment\n# escape=`\nFROM a\nRUN b `\nRUN c\n",
            [["RUN", 4, 4, []], ["RUN", 5, 5, []]],
        ),
        ("\n# escape=`\nFROM a\nRUN b \\\n c\n", [["RUN", 4, 5, []]]),
        # Heredocs.
        ("FROM a\nRUN <<EOF\nFROM b\n# c\n EOF\nEOF\n", [["RUN", 2, 6, ["EOF"]]]),
        ("FROM a\nRUN <<-EOF\n\tx\n\tEOF\nRUN b\n", [["RUN", 2, 4, ["EOF"]], ["RUN", 5, 5, []]]),
        ("FROM a\nCOPY <<'A' <<\"B C\" /x/\n1\nA\n2\nB C\n", [["COPY", 2, 6, ["A", "B C"]]]),
        ("FROM a\nRUN x <<EOF && \\\n  y\nz\nEOF\n", [["RUN", 2, 5, ["EOF"]]]),
        ("FROM a\nRUN x 3<< EOF\nz\nEOF\n", [["RUN", 2, 4, ["EOF"]]]),
        ("FROM a\nRUN x <<\\EOF\nz\nEOF\n", [["RUN", 2, 4, ["EOF"]]]),
        ('FROM a\nRUN x <<"E\\"F"\nz\nE"F\n', [["RUN", 2, 4, ['E"F']]]),
        ("FROM a\nONBUILD RUN <<EOF\nz\nEOF\n", [["ONBUILD", 2, 4, ["EOF"]]]),
        ("FROM a\r\nRUN <<EOF\r\nz\r\nEOF\r\n", [["RUN", 2, 4, ["EOF"]]]),
        ("FROM a\nRUN ${x:-'}'}\"$y${z#a}${w/a/b}$$\" <<EOF\nEOF\n", [["RUN", 2, 3, ["EOF"]]]),
        # These only look like one.
        ("FROM a\nRUN x <<<EOF\n", [["RUN", 2, 2, []]]),
        ("FROM a\nRUN x '<<EOF' \"<<EOF\" \\<<EOF a<<EOF $((1<<2)) <<''\n", [["RUN", 2, 2, []]]),
        ('FROM a\nRUN ["x", "<<EOF"]\n', [["RUN", 2, 2, []]]),
        ("FROM a\nCMD x <<EOF\n", [["CMD", 2, 2, []]]),
        # Docker doesn't look for one if it can't make out the words.
        ("FROM a\nRUN it's <<EOF\nRUN b\n", [["RUN", 2, 2, []], ["RUN", 3, 3, []]]),
        ('FROM a\nRUN "$x \\" <<EOF\n', [["RUN", 2, 2, []]]),
        ("FROM a\nRUN ${x[@]} <<EOF\n", [["RUN", 2, 2, []]]),
        ("FROM a\nRUN ${x:-y <<EOF\n", [["RUN", 2, 2, []]]),
    ],
)
def test_finds_where_instructions_end(source: str, expected: list[list[object]]) -> None:
    assert shape(read(source))[1:] == expected


@pytest.mark.parametrize(
    ("source", "continues"),
    [
        ("FROM a \\", True),
        ("FROM a \\\n", True),
        ("FROM a\nRUN b \\\n", True),
        ("FROM a\nRUN b \\\n  c \\ \r\n", True),
        ("FROM a\nRUN b \\\n# c\n\n", True),
        ("# escape=`\nFROM a\nRUN b `", True),
        ("FROM a\nRUN b \\\n  c\n", False),
        ("FROM a\nRUN b \\\\\n", False),
        ("# escape=`\nFROM a\nRUN b \\\n", False),
        ("FROM a\nRUN b <<E\n\\\nE\n", False),
    ],
)
def test_knows_when_the_last_line_still_continues(source: str, continues: bool) -> None:
    *others, item = every_instruction(read(source))
    assert item.continues == continues
    assert not any(other.continues for other in others)


@pytest.mark.parametrize(
    "line",
    [
        *("CMD [NaN]", 'CMD ["a", -Infinity]', "CMD [1e999]", "ONBUILD CMD [NaN]"),
        *('CMD ["a", 1] b', 'HEALTHCHECK CMD ["a"]', "HEALTHCHECK CMD [a, 1]", "HEALTHCHECK NONE"),
        'HEALTHCHECK CMD --x ["a", 1]',
    ],
)
def test_a_list_docker_reads_as_a_shell_command_is_valid(line: str) -> None:
    assert last(f"FROM a\n{line}\n").line == 2


@pytest.mark.parametrize(
    "args",
    [
        *("ENV A=" + "${a:-" * 5000 + "}" * 5000, "RUN <<E " + "${a:-" * 5000 + "}" * 5000),
        "CMD " + "[" * 200_000,
    ],
    ids=["ENV", "RUN", "CMD"],
)
def test_very_deep_nesting_is_an_error(args: str) -> None:
    with pytest.raises(ParseError, match="line 2: this is nested too deeply to read"):
        parse(f"FROM a\n{args}\n", "Dockerfile")


def test_stages_and_global_arguments() -> None:
    result = read("ARG V=1\nFROM --platform=linux/amd64 a:$V AS Build\nARG V\nfrom Build\nRUN b\n")
    assert [item.args for item in result.global_args] == ["V=1"]
    assert [(stage.name, stage.base) for stage in result.stages] == [
        ("Build", "a:$V"),
        (None, "Build"),
    ]
    assert result.stages[0].instructions[0].flags == ("--platform=linux/amd64",)
    assert [item.keyword for item in result.stages[0].instructions] == ["FROM", "ARG"]
    assert [item.keyword for item in result.stages[1].instructions] == ["FROM", "RUN"]


def test_comments_are_found_everywhere_but_in_heredocs() -> None:
    result = read("# syntax=x\n# a\nFROM a\nRUN b \\\n  # c\n  d <<E\n# e\nE\n#")
    assert result.comments == (1, 2, 5, 9)
    run = result.stages[0].instructions[1]
    assert run.args == "b   d <<E"
    assert [(heredoc.line, heredoc.end_line) for heredoc in run.heredocs] == [(7, 8)]


def test_the_escape_directive() -> None:
    assert (read("FROM a").escape, read("FROM a").escape_line) == ("\\", None)
    result = read('# syntax=x\n# escape=`\nFROM a\nENV A=1` 2 B="3`"4"\n')
    assert (result.escape, result.escape_line) == ("`", 2)
    assert result.stages[0].instructions[1].pairs == (("A", "1` 2"), ("B", '"3`"4"'))


@pytest.mark.parametrize(
    ("line", "flags", "args"),
    [
        ("COPY --from=b --chown=1:1  x y", ("--from=b", "--chown=1:1"), "x y"),
        ("RUN --mount=type=bind,source='a b' -- --x", ("--mount=type=bind,source='a b'",), "--x"),
        ("RUN a --b", (), "a --b"),
        ("RUN", (), ""),
    ],
)
def test_flags_come_before_the_rest(line: str, flags: tuple[str, ...], args: str) -> None:
    item = last(f"FROM a\n{line}\n")
    assert (item.flags, item.args) == (flags, args)


@pytest.mark.parametrize(
    ("line", "pairs"),
    [
        ("ENV A=1 B='x y' C=a\\ b", [("A", "1"), ("B", "'x y'"), ("C", "a\\ b")]),
        ('ENV A="it\'s"', [("A", '"it\'s"')]),
        ("ENV A=1 \\\n  # c\n  B=2", [("A", "1"), ("B", "2")]),
        ("ENV A b  c=d", [("A", "b  c=d")]),
        ("ENV A=", [("A", "")]),
        ("LABEL a.b=1 \"c d\"=2", [("a.b", "1"), ('"c d"', "2")]),
        ("ARG A B=1 C=", [("A", None), ("B", "1"), ("C", "")]),
        ("ENV --unset A B", []),
        ("ENV --unset=false A=1", [("A", "1")]),
        ("ONBUILD ENV A=1", []),
        ("RUN A=1", []),
    ],
)  # fmt: skip
def test_what_an_instruction_sets(line: str, pairs: list[tuple[str, str | None]]) -> None:
    assert list(last(f"FROM a\n{line}\n").pairs) == pairs


@pytest.mark.parametrize(
    ("source", "spans"),
    [
        ("FROM a\nENV A=1  B='x y' C=\n", [(2, 6, 2, 7), (2, 11, 2, 16), (2, 19, 2, 19)]),
        ("FROM a\n  env  A  b c \n", [(2, 10, 2, 13)]),
        ("FROM a\nARG A B=1\n", [(2, 5, 2, 5), (2, 8, 2, 9)]),
        ("FROM a\nENV A=1 \\\n# c\n  B=2\\\n3\n", [(2, 6, 2, 7), (4, 4, 5, 1)]),
        ("FROM a\nRUN A=1\n", []),
    ],
)
def test_where_the_values_are(source: str, spans: list[tuple[int, int, int, int]]) -> None:
    assert [dataclasses.astuple(span) for span in last(source).spans] == spans


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("", "'Dockerfile' has no FROM instruction"),
        ("# a\nARG A\n", "'Dockerfile' has no FROM instruction"),
        ("\n# a\nRUN a\nFROM b\n", "line 3: RUN comes before the first FROM"),
        ("FROM a\nRUN b \\\n  c\nRNU d\n", "line 4: 'RNU' isn't a Dockerfile instruction"),
        ("FROM a\nrnu d\n", "line 2: 'rnu' isn't a Dockerfile instruction"),
        ("FROM a\nßa b\n", "line 2: 'ßa' isn't a Dockerfile instruction"),
        ("FROM a\n\\\n", "line 2: there's no instruction, only a '\\'"),
        ("# escape=`\nFROM a\n`\n# b\n", "line 3: there's no instruction, only a '`'"),
        ("FROM a\nONBUILD FROM b\n", "line 2: ONBUILD can't have FROM"),
        ("FROM a\nRUN b\nRUN <<A <<B\nA\nb\n", "line 3: the heredoc B has no line that ends it"),
        ('FROM a\nCMD ["a", 1]\n', "line 2: CMD has a list with something that isn't a string"),
        ('FROM a\nHEALTHCHECK CMD ["a", 1]\n', "line 2: HEALTHCHECK has a list with something"),
        ("FROM a\nHEALTHCHECK --retries=1 cmd\t[1]\n", "line 2: HEALTHCHECK has a list with"),
        ('FROM a\nONBUILD HEALTHCHECK CMD ["a", 1]\n', "line 2: HEALTHCHECK has a list with"),
        ("# escape=x\nFROM a\n", "line 1: escape has to be \\ or `, not 'x'"),
        ("# syntax=a\n# syntax=b\nFROM a\n", "line 2: there can be only one syntax directive"),
        ("FROM\n", "line 1: FROM has to be like 'FROM image' or 'FROM image AS name'"),
        ("FROM a AS\n", "line 1: FROM has to be like"),
        ("FROM a IS b\n", "line 1: FROM has to be like"),
        ("FROM a AS 1b\n", "line 1: '1b' can't be a stage's name"),
        ("FROM a\nENV MSG it's\n", "line 2: ENV MSG has a ' without a second one"),
        ('FROM a\nLABEL a="b\n', 'line 2: LABEL a has a " without a second one'),
        ("FROM a\nARG A=${b\n", "line 2: ARG A has a ${ that Docker can't read"),
        ("FROM a\nENV A=${b:-c\n", "line 2: ENV A has a ${ without a }"),
        ("FROM a\nLABEL a\n", "line 2: LABEL has 'a' without a value"),
        ("FROM a\nONBUILD ENV A\n", "line 2: ENV has 'A' without a value"),
        # Docker accepts this one, and stops when an image is built from this one.
        ("FROM a\nONBUILD ENV A=it's\n", "line 2: ENV A has a ' without a second one"),
        ("FROM a\nARG =1\n", "line 2: ARG has '=1' without a name"),
        ("FROM a\nARG\n", "line 2: ARG has no name"),
    ],
)
def test_an_invalid_file_gives_the_line(source: str, message: str) -> None:
    with pytest.raises(ParseError, match=re.escape(message)):
        parse(source, "Dockerfile")
