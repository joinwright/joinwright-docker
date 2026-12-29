"""What generators write: the functions in joinwright_docker.ops, and the values they take."""

import re

import pytest
from joinwright.errors import PlanError
from joinwright.ops import SetKey

from joinwright_docker.backend import DockerfileBackend
from joinwright_docker.ops import GLOBAL, LAST, set_arg, set_env, set_label

BACKEND = DockerfileBackend()


def test_they_make_a_set_key() -> None:
    """The manifest records these keys, so they can't change."""
    assert set_env("Dockerfile", "A", "1") == SetKey("Dockerfile", ("@only", "ENV", "A"), "1")
    assert set_env("Dockerfile", "A", "1", stage=LAST).keys == ("@last", "ENV", "A")
    assert set_arg("Dockerfile", "A", "1", stage=GLOBAL).keys == ("@global", "ARG", "A")
    # Docker ignores the case of a stage's name.
    assert set_label("Dockerfile", "a.b", "1", stage="Build").keys == ("build", "LABEL", "a.b")


# What's written was compared with what BuildKit 0.35.2 reads from it.
@pytest.mark.parametrize(
    ("value", "escape", "written"),
    [
        ("8080", "\\", "8080"),
        ("a=b", "\\", "a=b"),
        ("", "\\", '""'),
        ("a b", "\\", '"a b"'),
        ("a\tb", "\\", '"a\tb"'),
        ("it's", "\\", '"it\'s"'),
        ('say "hi"', "\\", r'"say \"hi\""'),
        ("C:\\app\\", "\\", r'"C:\\app\\"'),
        ("C:\\app\\", "`", '"C:\\app\\"'),
        ("a`b", "`", '"a``b"'),
        ("#1", "\\", '"#1"'),
        ("é <<EOF", "\\", '"é <<EOF"'),
    ],
)
def test_values_are_escaped(value: str, escape: str, written: str) -> None:
    source = f"# escape={escape}\nFROM a\nRUN b\n"
    op = set_env("Dockerfile", "A", value)
    result = BACKEND.apply(source, op)
    assert result == f"# escape={escape}\nFROM a\nENV A={written}\nRUN b\n"
    assert BACKEND.apply(result, op) == result


@pytest.mark.parametrize(
    ("written", "value"),
    [
        ("a\\ b", "a b"),
        ("'a\\b'", "a\\b"),
        ('"a\\b\\\\"', "a\\b\\"),
        ("a'b'\"c\"d", "abcd"),
        ('"\\$5"', None),
        ("'$5'", None),
    ],
)
def test_values_are_read_as_docker_does(written: str, value: str | None) -> None:
    source = f"FROM a\nLABEL a={written}\n"
    if value is None:  # it's a dollar sign, which we can't write yet
        op = SetKey("Dockerfile", ("@only", "LABEL", "a"), "$5")
        with pytest.raises(PlanError, match=r"can't have a '\$' yet"):
            BACKEND.apply(source, op)
    else:
        assert BACKEND.apply(source, set_label("Dockerfile", "a", value)) == source


@pytest.mark.parametrize("value", ["$HOME", "a\nb", "a\rb", "a\0", 8080, None])
def test_refuses_values_it_cant_write(value: str) -> None:
    with pytest.raises(PlanError, match="value"):
        set_env("Dockerfile", "PORT", value)


@pytest.mark.parametrize("name", ["1A", "A B", "A=B", "A\n", "a.b"])
def test_refuses_names_that_arent_plain(name: str) -> None:
    for make in (set_env, set_arg):
        with pytest.raises(PlanError, match="name has to be"):
            make("Dockerfile", name, "1")
    if name not in ("1A", "a.b"):
        with pytest.raises(PlanError, match="label's name can only have"):
            set_label("Dockerfile", name, "1")


@pytest.mark.parametrize(
    ("path", "stage", "message"),
    [
        ("app.py", None, "has to be named Dockerfile or Dockerfile.*"),
        ("Dockerfile.toml", None, "joinwright reads a file that ends in .toml as toml"),
        ("Dockerfile", GLOBAL, "only an ARG can be GLOBAL"),
        ("Dockerfile", "0", "stage has to be a stage's name, LAST or GLOBAL, not '0'"),
        ("Dockerfile", "@first", "stage has to be a stage's name"),
    ],
)
def test_refuses_places_that_cant_be_right(path: str, stage: str | None, message: str) -> None:
    with pytest.raises(PlanError, match=re.escape(message)):
        set_env(path, "A", "1", stage=stage)
