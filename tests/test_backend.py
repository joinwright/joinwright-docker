"""The backend on its own: which files it's for, where a value goes, and what it leaves alone."""

import dataclasses
import json
from pathlib import Path

import pytest
from joinwright import Operation, ops
from joinwright.backends import EditBackend
from joinwright.errors import ConflictError, ParseError, UnsupportedOperationError

from joinwright_docker._dockerfile import parse
from joinwright_docker.backend import DockerfileBackend
from joinwright_docker.ops import GLOBAL, LAST, set_arg, set_env, set_label

BACKEND = DockerfileBackend()
COLLECTED = Path(__file__).parent / "dockerfiles"
VALID = [
    name
    for name, answer in json.loads((COLLECTED / "answers.json").read_text()).items()
    if "error" not in answer
]
PORT = set_env("Dockerfile", "PORT", "8080")
TWO = "FROM a AS Build\nRUN b\n\n# The app.\nFROM c\nRUN d\n"


def overwrite(source: str, op: ops.SetKey) -> str:
    """What joinwright does to update a value, and with --overwrite."""
    result = BACKEND.apply(source, dataclasses.replace(op, replace=True))
    assert BACKEND.apply(result, op) == result
    return result


def test_is_an_edit_backend_without_equivalent() -> None:
    assert isinstance(BACKEND, EditBackend)
    assert not hasattr(BACKEND, "equivalent")


@pytest.mark.parametrize("path", ["Dockerfile", "Dockerfile.dev", "docker/Dockerfile"])
def test_supports_its_operations_on_dockerfiles(path: str) -> None:
    assert BACKEND.supports(set_env(path, "PORT", "8080"))


@pytest.mark.parametrize(
    "path",
    [
        "app.py",
        "notes.txt",
        "dockerfile",
        "MyDockerfile",
        "Dockerfile/x",
        "Dockerfile.dockerignore",
    ],
)
def test_stays_out_of_other_files(path: str) -> None:
    op = ops.SetKey(path, ("@only", "ENV", "PORT"), "8080")
    assert not BACKEND.supports(op)
    BACKEND.validate("not a Dockerfile", path)
    with pytest.raises(UnsupportedOperationError):
        BACKEND.apply("FROM a\n", op)


@pytest.mark.parametrize(
    "op",
    [
        ops.ReplaceRegion("Dockerfile", "deps", "RUN x"),
        ops.SetKey("Dockerfile", "a.b", "c"),
        ops.SetKey("Dockerfile", ("@only", "RUN", "x"), "c"),
        ops.SetKey("Dockerfile", ("a", "b", "c", "d"), "e"),
    ],
)
def test_leaves_other_operations_alone(op: Operation) -> None:
    assert not BACKEND.supports(op)
    assert BACKEND.describe(op) is None
    assert BACKEND.identity(op) is None
    with pytest.raises(UnsupportedOperationError):
        BACKEND.apply("FROM a\n", op)


@pytest.mark.parametrize(
    ("op", "identity"),
    [
        (PORT, "ENV PORT in the only stage"),
        (set_label("Dockerfile", "a.b", "x", stage=LAST), "LABEL a.b in the last stage"),
        (set_arg("Dockerfile", "V", "1", stage=GLOBAL), "ARG V above the first FROM"),
        (set_arg("Dockerfile", "V", "1", stage="Build"), "ARG V in stage 'build'"),
    ],
)
def test_the_identity_has_the_stage_and_not_the_value(op: ops.SetKey, identity: str) -> None:
    assert BACKEND.identity(op) == identity
    assert BACKEND.identity(dataclasses.replace(op, value="other")) == identity


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("FROM a\nRUN b\n", "FROM a\nENV PORT=8080\nRUN b\n"),
        ("FROM a", "FROM a\nENV PORT=8080"),
        ("\ufefffrom a\n", "\ufefffrom a\nENV PORT=8080\n"),
        # Below the ENV and ARG lines at the top, however they're written.
        (
            "FROM a\n\nARG V\nenv A=1 \\\n  # c\n  B=2\nRUN b\nENV C=3\n",
            "FROM a\n\nARG V\nenv A=1 \\\n  # c\n  B=2\nENV PORT=8080\nRUN b\nENV C=3\n",
        ),
        # Around what isn't an instruction.
        ("FROM a\nRUN <<E\nENV PORT=1\nE\n", "FROM a\nENV PORT=8080\nRUN <<E\nENV PORT=1\nE\n"),
        ("# escape=`\nFROM a\nRUN b `\n c\n", "# escape=`\nFROM a\nENV PORT=8080\nRUN b `\n c\n"),
        ("FROM a\nRUN b \\", "FROM a\nENV PORT=8080\nRUN b \\"),
        # PORT above FROM is only for FROM, and other names aren't PORT.
        ("ARG PORT=1\nFROM a\nRUN b\n", "ARG PORT=1\nFROM a\nENV PORT=8080\nRUN b\n"),
        ("FROM a\nRUN b\nENV PORTS=1 X='PORT=2'\n", None),
        ("FROM a\nLABEL PORT=1\n", None),
        # Never in a region, since joinwright replaces all of it.
        (
            "FROM a\n# BEGIN joinwright:x\nENV A=1\n# END joinwright:x\nRUN b\n",
            "FROM a\n# BEGIN joinwright:x\nENV A=1\n# END joinwright:x\nENV PORT=8080\nRUN b\n",
        ),
        (
            "FROM a\n# BEGIN joinwright:x\nENV A=1\nRUN b\n# END joinwright:x\n",
            "FROM a\nENV PORT=8080\n# BEGIN joinwright:x\nENV A=1\nRUN b\n# END joinwright:x\n",
        ),
        ("FROM a\n# BEGIN joinwright:x\nENV A=1\n", None),
        ("FROM a\n# END joinwright:x\n", None),
    ],
)
def test_a_new_variable_goes_at_the_top(source: str, expected: str | None) -> None:
    result = BACKEND.apply(source, PORT)
    assert result == (expected or source.replace("FROM a\n", "FROM a\nENV PORT=8080\n"))
    BACKEND.validate(result, "Dockerfile")
    assert BACKEND.apply(result, PORT) == result
    assert BACKEND.remove(result, PORT) == source


@pytest.mark.parametrize(
    ("op", "source", "expected"),
    [
        (set_label("Dockerfile", "a", "x y"), "FROM a\nCMD b\n\n# end\n", "2 LABEL a=\"x y\""),
        (set_label("Dockerfile", "a", "1", stage="BUILD"), TWO, "2 LABEL a=1"),
        (set_label("Dockerfile", "a", "1", stage=LAST), TWO, "6 LABEL a=1"),
        (set_arg("Dockerfile", "V", "1", stage="build"), TWO, "1 ARG V=1"),
        (set_env("Dockerfile", "V", "", stage=LAST), TWO, '5 ENV V=""'),
        (set_arg("Dockerfile", "V", "1", stage=GLOBAL), TWO, "0 ARG V=1"),
        (set_arg("Dockerfile", "V", "1", stage=GLOBAL), "\ufeffFROM a\n", "0 ARG V=1"),
        (
            set_arg("Dockerfile", "V", "1", stage=GLOBAL),
            "# syntax=x\nARG A\n\n# base\nFROM a\nARG V=2\n",
            "2 ARG V=1",
        ),
        (set_arg("Dockerfile", "V", "1", stage=GLOBAL), "# syntax=x\n# b\nFROM a\n", "2 ARG V=1"),
    ],
)  # fmt: skip
def test_where_the_others_go(op: ops.SetKey, source: str, expected: str) -> None:
    after, line = expected.split(" ", 1)
    text = source.removeprefix("\ufeff")
    lines = text.split("\n")
    lines.insert(int(after), line)
    result = BACKEND.apply(source, op)
    assert result == source.removesuffix(text) + "\n".join(lines)
    assert BACKEND.apply(result, op) == result
    assert BACKEND.remove(result, op) == source


@pytest.mark.parametrize("name", VALID)
def test_collected_files_only_get_the_new_lines(name: str) -> None:
    source = (COLLECTED / "files" / name).read_bytes().decode().replace("\r\n", "\n")
    dockerfile = parse(source, "Dockerfile")
    names = [stage.name or LAST for stage in dockerfile.stages]  # only the last has none
    result, added = source, []
    for stage in (GLOBAL, *names):
        for make in (set_arg, *(() if stage == GLOBAL else (set_env, set_label))):
            op = make("Dockerfile", f"NEW_{make.__name__}", "a b", stage=stage)
            try:
                result = BACKEND.apply(result, op)
            except ConflictError as exc:  # one file ends in a backslash
                assert "would become part of it" in str(exc)
                continue
            assert BACKEND.apply(result, op) == result
            added.append(op)
    lines = result.split("\n")
    assert [line for line in lines if "NEW_set_" not in line] == source.split("\n")
    assert len(lines) == len(source.split("\n")) + len(added)
    for op in added:
        result = BACKEND.remove(result, op)
    assert result == source


@pytest.mark.parametrize(
    "env",
    [
        "ENV PORT=8080",
        'env A=1 PORT="8080" B="x y"',
        "ENV PORT='80'8\\0",
        "ENV PORT 8080",
        "ENV A=1 \\\n  PORT=80\\\n80",
        "ENV PORT=8080\nENV PORT=8080",
        "ARG PORT=1\nENV PORT=8080",
    ],
)
def test_finds_the_value_however_its_written(env: str) -> None:
    source = f"FROM a\n{env}\n"
    assert BACKEND.apply(source, PORT) == source


@pytest.mark.parametrize(
    ("env", "updated"),
    [
        ("ENV PORT=80", "ENV PORT=8080"),
        ("ENV PORT 80 80", "ENV PORT 8080"),
        ("ENV PORT=", "ENV PORT=8080"),
        ("ENV PORT=$OTHER", "ENV PORT=8080"),
        ("ENV  A=1  PORT='8 0'   B=2", "ENV  A=1  PORT=8080   B=2"),
        ('ENV PORT="80"', 'ENV PORT="8080"'),
        ("ENV A=1 \\\n  # c\n  PORT=80 \\\n  B=2", "ENV A=1 \\\n  # c\n  PORT=8080 \\\n  B=2"),
    ],
)
def test_another_value_is_a_conflict_and_can_be_replaced(env: str, updated: str) -> None:
    source = f"FROM a\nRUN b\n{env}\nRUN c\n"
    with pytest.raises(ConflictError, match=r"line 3 already sets PORT to .*, not 8080, and join"):
        BACKEND.apply(source, PORT)
    assert overwrite(source, PORT) == f"FROM a\nRUN b\n{updated}\nRUN c\n"


def test_an_argument_without_a_default_is_another_one() -> None:
    op = set_arg("Dockerfile", "V", "1 2")
    with pytest.raises(ConflictError, match='line 2 has ARG V without a default, not "1 2"'):
        BACKEND.apply("FROM a\nARG A V B\n", op)
    assert overwrite("FROM a\nARG A V B\n", op) == 'FROM a\nARG A V="1 2" B\n'


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ("FROM a\nENV PORT=1\nENV PORT=8080\n", "PORT is set 2 times, on line 2 and 3"),
        ("FROM a\nENV PORT=1 PORT=2\n", "PORT is set 2 times, on line 2"),
        ("FROM a\nENV PORT=8\\\n0\n", "the value of PORT is on lines 2 to 3"),
        (
            "FROM a\n# BEGIN joinwright:x\nENV PORT=1\n# END joinwright:x\n",
            "line 3 sets PORT in a region",
        ),
        ("FROM a\nENV $X=1\n", r"line 2 has \$X as a name"),
        ("FROM a\nENV --unset PORT\n", "line 2 removes PORT with --unset"),
        ("FROM a\nARG A PORT=1\n", "line 2 declares PORT as a build argument"),
        ("FROM a \\", r"line 1 is the last one and ends in '\\\\'"),
        ("# BEGIN joinwright:x\nFROM a\nRUN b\n# END joinwright:x\n", "line 2 is in a region"),
        (TWO, r'2 stages, so the edit has to say which: Build \(line 1\), unnamed \(line 5, the l'),
    ],
)  # fmt: skip
def test_stops_when_it_isnt_clear_what_to_do(source: str, reason: str) -> None:
    BACKEND.validate(source, "Dockerfile")  # it isn't wrong
    for op in (PORT, dataclasses.replace(PORT, replace=True)):
        with pytest.raises(ConflictError) as caught:
            BACKEND.apply(source, op)
        assert caught.value.hint
    with pytest.raises(ConflictError, match=reason):
        overwrite(source, PORT)


@pytest.mark.parametrize(
    ("stage", "source", "message"),
    [
        (
            "builder",
            TWO,
            "no stage 'builder'. The stages are: Build (line 1), unnamed (line 5, the",
        ),
        ("b", "FROM a\n", "there's no stage 'b'. The only stage is unnamed (line 1)"),
        ("b", "FROM a AS b\nFROM c AS B\n", "2 stages are named 'b': b (line 1), B (line 2, the"),
        (None, "FROM a\nFROM b\n", "the file has 2 stages, so the edit has to say which"),
    ],
)
def test_lists_the_stages(stage: str | None, source: str, message: str) -> None:
    with pytest.raises(ConflictError) as caught:
        BACKEND.apply(source, set_env("Dockerfile", "A", "1", stage=stage))
    assert message in str(caught.value)


def test_a_global_argument_stays_out_of_a_region() -> None:
    source = "# BEGIN joinwright:x\nFROM a\n# END joinwright:x\n"
    with pytest.raises(ConflictError, match="line 2 is in a region"):
        BACKEND.apply(source, set_arg("Dockerfile", "V", "1", stage=GLOBAL))


@pytest.mark.parametrize(
    ("env", "reason"),
    [
        ("ENV PORT=8080 A=1", "it shares a line with other values"),
        ("ENV PORT=8080\nENV PORT=8080", "it's set more than once"),
        ("ENV \\\n  PORT=8080", "it's on more than one line"),
        ("ENV PORT=8080 \\", "it's on more than one line"),
        ("# BEGIN joinwright:x\nENV PORT=8080\n# END joinwright:x", "it's in a region"),
    ],
)
def test_only_removes_a_line_of_its_own(env: str, reason: str) -> None:
    source = f"FROM a\n{env}\n"
    assert BACKEND.apply(source, PORT) == source
    with pytest.raises(ConflictError, match=reason):
        BACKEND.remove(source, PORT)


def test_removing_the_first_line_keeps_the_byte_order_mark() -> None:
    op = set_arg("Dockerfile", "V", "1", stage=GLOBAL)
    assert BACKEND.remove("\ufeffARG V=1\nFROM a\n", op) == "\ufeffFROM a\n"


def test_a_value_has_no_keys_inside() -> None:
    """joinwright asks this before it replaces a value."""
    with pytest.raises(ConflictError, match="PORT is a value"):
        BACKEND.apply("FROM a\n", ops.SetKey("Dockerfile", ("@only", "ENV", "PORT", "x"), 0))


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("", "'Dockerfile' has no FROM"),
        ("FROM a\nENV PORT=8080 # why\n", "line 2: ENV has '#' without a '='"),
        ("FROM a\n<<<<<<< HEAD\n", "line 2: '<<<<<<<' isn't a Dockerfile instruction"),
    ],
)
def test_an_invalid_file_says_where(source: str, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        BACKEND.validate(source, "Dockerfile")
    with pytest.raises(ParseError, match=message):
        BACKEND.apply(source, PORT)
