"""The backend on its own: which files it's for, what it reads, and what it changes."""

import pytest
from joinwright import Operation, ops
from joinwright.backends import EditBackend
from joinwright.errors import ConflictError, ParseError, PlanError, UnsupportedOperationError

from joinwright_docker.backend import DockerfileBackend
from joinwright_docker.experimental import SetEnv

BACKEND = DockerfileBackend()


def set_port(source: str, value: str = "8080") -> str:
    return BACKEND.apply(source, SetEnv("Dockerfile", "PORT", value))


def test_is_an_edit_backend_without_equivalent() -> None:
    assert isinstance(BACKEND, EditBackend)
    assert not hasattr(BACKEND, "equivalent")


@pytest.mark.parametrize(
    "path", ["Dockerfile", "Dockerfile.dev", "docker/Dockerfile", "a/Dockerfile.py"]
)
def test_supports_its_operation_on_dockerfiles(path: str) -> None:
    assert BACKEND.supports(SetEnv(path, "PORT", "8080"))


@pytest.mark.parametrize(
    "path",
    [
        "app.py",
        "notes.txt",
        "dockerfile",
        "MyDockerfile",
        "Dockerfiles/x",
        "Dockerfile.dockerignore",
    ],
)
def test_stays_out_of_other_files(path: str) -> None:
    op = SetEnv(path, "PORT", "8080")
    assert not BACKEND.supports(op)
    BACKEND.validate("not a Dockerfile", path)
    with pytest.raises(UnsupportedOperationError):
        BACKEND.apply("FROM a\n", op)


@pytest.mark.parametrize(
    "op", [ops.ReplaceRegion("Dockerfile", "deps", "RUN x"), ops.SetKey("Dockerfile", "a", "b")]
)
def test_leaves_joinwrights_operations_alone(op: Operation) -> None:
    assert not BACKEND.supports(op)
    assert BACKEND.describe(op) is None
    with pytest.raises(UnsupportedOperationError):
        BACKEND.apply("FROM a\n", op)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("FROM a\nRUN b\n", "FROM a\nENV PORT=8080\nRUN b\n"),
        ("FROM a", "FROM a\nENV PORT=8080"),
        ("\ufefffrom a\n", "\ufefffrom a\nENV PORT=8080\n"),
        (
            "# syntax=docker/dockerfile:1\nARG V=1\n\n# base \\\nFROM a:$V\n\n  run\tb  \n# end\n",
            "# syntax=docker/dockerfile:1\nARG V=1\n\n# base \\\nFROM a:$V\nENV PORT=8080\n"
            "\n  run\tb  \n# end\n",
        ),
        # PORT before FROM is only for FROM, and other names aren't PORT.
        ("ARG PORT=1\nFROM a\nARG X\n", "ARG PORT=1\nFROM a\nENV PORT=8080\nARG X\n"),
        ("FROM a\nENV PORTS=1 X='PORT=2'\n", "FROM a\nENV PORT=8080\nENV PORTS=1 X='PORT=2'\n"),
        # A region that ended before FROM, and one after it.
        (
            "# BEGIN joinwright:a\nARG V\n# END joinwright:a\nFROM a\n# BEGIN joinwright:b\n",
            "# BEGIN joinwright:a\nARG V\n# END joinwright:a\nFROM a\nENV PORT=8080\n"
            "# BEGIN joinwright:b\n",
        ),
    ],
)
def test_adds_one_line_after_from(source: str, expected: str) -> None:
    result = set_port(source)
    assert result == expected
    BACKEND.validate(result, "Dockerfile")
    assert set_port(result) == result


@pytest.mark.parametrize(
    "env",
    [
        "ENV PORT=8080",
        'env A=1 PORT="8080" B="x y"',
        "ENV PORT='8080'",
        "ENV PORT 8080",
        "ARG PORT=1\nENV PORT=8080",
    ],
)
def test_finds_the_value_however_its_written(env: str) -> None:
    source = f"FROM a\n{env}\n"
    assert set_port(source) == source


@pytest.mark.parametrize(
    "env",
    [
        "ENV PORT=80",
        "ENV PORT 80 80",
        "ENV PORT=$OTHER",
        "ENV PORT=80\\80",
        "ENV PORT=8080\nENV PORT=80",
        "ENV PORT=",
    ],
)
def test_another_value_is_a_conflict(env: str) -> None:
    with pytest.raises(ConflictError, match=r"line \d already sets PORT"):
        set_port(f"FROM a\n{env}\n")


@pytest.mark.parametrize("env", ["ENV PORT=", 'ENV PORT=""'])
def test_a_conflict_shows_an_empty_value(env: str) -> None:
    with pytest.raises(ConflictError, match='line 2 already sets PORT to "", not 8080, and'):
        set_port(f"FROM a\n{env}\n")


def test_a_build_argument_is_a_conflict() -> None:
    with pytest.raises(ConflictError, match="line 2 declares PORT as a build argument"):
        set_port("FROM a\nARG A PORT=1\n")


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ("FROM a\nFROM b\n", "line 2 starts a second stage"),
        ("FROM a\nRUN b \\\n  c\n", "line 2 continues"),
        ("FROM a\nRUN b \\  \n  c\n", "line 2 continues"),
        # The last line of the file: a line added after it would be part of the instruction.
        ("FROM a \\", "line 1 continues"),
        ("FROM a \\\n", "line 1 continues"),
        ("FROM a\nRUN b \\\n", "line 2 continues"),
        ("FROM a\nRUN <<EOF\nENV PORT=1\nEOF\n", "line 2 starts a heredoc"),
        ("FROM a\nCOPY <<-'E' /x\nhi\nE\n", "line 2 starts a heredoc"),
        ("# syntax=x\n# Escape = `\nFROM a\nRUN b `\n c\n", "line 2 changes the escape"),
        ("# BEGIN joinwright:x\nFROM a\n# END joinwright:x\n", "line 2 has FROM in a joinwright"),
        ("FROM a\nENV $X=1\n", "line 2 has an ENV whose names"),
        ("FROM a\nENV --unset PORT\n", "line 2 has an ENV with --unset"),
    ],
)
def test_stops_at_what_it_cant_read(source: str, reason: str) -> None:
    BACKEND.validate(source, "Dockerfile")  # it isn't wrong
    with pytest.raises(UnsupportedOperationError, match=reason) as caught:
        set_port(source)
    # Setting it by hand wouldn't help: the next run would stop here too.
    assert caught.value.hint == (
        "Generators that use SetEnv can't change Dockerfile while that line is like this."
    )


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("", "'Dockerfile' has no FROM"),
        ("ARG A\n", "'Dockerfile' has no FROM"),
        ("RUN a\nFROM b\n", "line 1: RUN comes before the first FROM"),
        ("FROM a\nENV PORT=8080 # why\n", "line 2: ENV has '#' without a '='"),
        ("FROM a\nENV A=1 B PORT=8080\n", "line 2: ENV has 'B' without a '='"),
        ("FROM a\nENV PORT\n", "line 2: ENV has 'PORT' without a value"),
        ("FROM a\nENV\n", "line 2: ENV has no variable"),
        ("FROM a\nENV A=1 =2\n", "line 2: ENV has '=2' without a name"),
        ("FROM a\nENV MSG it's\n", "line 2: ENV MSG has a ' without a second one"),
        ("FROM a\nENV A='1\n", "line 2: ENV A has a ' without a second one"),
        ("FROM a\n<<<<<<< HEAD\n", "line 2: '<<<<<<<' isn't a Dockerfile instruction"),
    ],
)
def test_an_invalid_file_says_where(source: str, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        BACKEND.validate(source, "Dockerfile")
    with pytest.raises(ParseError, match=message):
        set_port(source)


@pytest.mark.parametrize("value", ["", "a b", "it's", "#1", "a=b", "é", "<<EOF", "x;y", "*"])
def test_values_are_quoted_when_needed(value: str) -> None:
    result = set_port("FROM a\n", value)
    assert set_port(result, value) == result
    if value != "a=b":
        assert f'ENV PORT="{value}"' in result


@pytest.mark.parametrize("value", ["$HOME", 'a"b', "a\\b", "a\nb", "a\tb", 8080])
def test_rejects_values_it_cant_write(value: str) -> None:
    with pytest.raises(PlanError, match="value"):
        SetEnv("Dockerfile", "PORT", value)


@pytest.mark.parametrize("name", ["", "1A", "A B", "A=B", "A\n", None])
def test_rejects_names_that_arent_plain(name: str) -> None:
    with pytest.raises(PlanError, match="name must be"):
        SetEnv("Dockerfile", name, "1")
