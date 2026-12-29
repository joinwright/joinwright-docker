"""Generators that use this package, run by the installed joinwright."""

import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from joinwright import Context, Generator, NoOptions, Operation, Plan, generator, ops
from joinwright.errors import ConflictError, HandEditError
from joinwright.testing import Project

from joinwright_docker.ops import GLOBAL, LAST, set_arg, set_env, set_label

EXAMPLE = Path(__file__).parent.parent / "examples" / "values"
MANIFEST = ".joinwright/manifest.toml"
SOURCE = "# The app.\nFROM a AS build\nRUN b\n\nFROM c\nCMD d\n"

Make = Callable[[str], ops.SetKey]
# Each operation, and the line it writes for "1".
MAKES: list[tuple[Make, str]] = [
    (lambda value: set_env("Dockerfile", "NAME", value, stage=LAST), "ENV NAME=1"),
    (lambda value: set_arg("Dockerfile", "NAME", value, stage="build"), "ARG NAME=1"),
    (lambda value: set_arg("Dockerfile", "NAME", value, stage=GLOBAL), "ARG NAME=1"),
    (lambda value: set_label("Dockerfile", "NAME", value, stage=LAST), "LABEL NAME=1"),
]
each_operation = pytest.mark.parametrize(
    ("make", "line"), MAKES, ids=["ENV", "ARG", "global ARG", "LABEL"]
)


def joinwright(project: Project, *args: str) -> str:
    command = [str(Path(sys.executable).parent / "joinwright"), *args]
    done = subprocess.run(command, cwd=project.root, capture_output=True, text=True, check=True)
    return done.stdout + done.stderr


def makes(*operations: Operation) -> Generator[Any]:
    @generator("web", options=NoOptions, identity=())
    def web(opts: NoOptions, ctx: Context) -> Plan:
        """Make these operations. Each call is another version of the generator."""
        return Plan(list(operations))

    return web


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project(tmp_path, {"Dockerfile": SOURCE})


@each_operation
def test_a_changed_value_is_updated_in_place(project: Project, make: Make, line: str) -> None:
    project.assert_idempotent(makes(make("1")))
    first = project.read("Dockerfile")
    assert first.replace(f"{line}\n", "") == SOURCE
    result = project.run(makes(make("2")))
    assert not result.warnings
    assert project.read("Dockerfile") == first.replace(line, line.replace("1", "2"))
    project.assert_idempotent(makes(make("2")))


@each_operation
def test_a_hand_edit_stops_the_run(project: Project, make: Make, line: str) -> None:
    project.run(makes(make("1")))
    by_hand = project.read("Dockerfile").replace(line, line.replace("1", "9"))
    project.write("Dockerfile", by_hand)
    manifest = project.read(MANIFEST)
    with pytest.raises(HandEditError, match="changed by hand"):
        project.run(makes(make("2")))
    assert (project.read("Dockerfile"), project.read(MANIFEST)) == (by_hand, manifest)

    project.run(makes(make("2")), on_hand_edit="keep")
    assert project.read("Dockerfile") == by_hand


@each_operation
def test_overwrite_replaces_a_hand_edit(project: Project, make: Make, line: str) -> None:
    project.run(makes(make("1")))
    first = project.read("Dockerfile")
    project.write("Dockerfile", first.replace(line, line.replace("1", "9")))
    project.run(makes(make("2")), on_hand_edit="overwrite")
    assert project.read("Dockerfile") == first.replace(line, line.replace("1", "2"))


@each_operation
def test_prune_removes_what_isnt_generated_any_more(
    project: Project, make: Make, line: str
) -> None:
    project.run(makes(make("1")))
    project.run(makes(make("2")))
    assert "no longer generates this" in project.run(makes()).warnings[0]
    joinwright(project, "prune")
    assert project.read("Dockerfile") == SOURCE


@each_operation
def test_prune_leaves_a_hand_edit(project: Project, make: Make, line: str) -> None:
    project.run(makes(make("1")))
    by_hand = project.read("Dockerfile").replace(line, line.replace("1", "9"))
    project.write("Dockerfile", by_hand)
    project.run(makes())
    assert "(changed by hand)" in joinwright(project, "prune")
    assert project.read("Dockerfile") == by_hand


def test_prune_leaves_what_was_there_before(project: Project) -> None:
    source = SOURCE.replace("CMD", "ENV NAME=1\nCMD")
    project.write("Dockerfile", source)
    project.run(makes(MAKES[0][0]("1")))
    project.run(makes())
    joinwright(project, "prune")
    assert project.read("Dockerfile") == source


@pytest.mark.parametrize("on_hand_edit", ["stop", "overwrite"])
@pytest.mark.parametrize("value", ["1", "2"])
def test_a_later_run_stops_when_the_stage_is_gone(
    project: Project, value: str, on_hand_edit: str
) -> None:
    make = MAKES[1][0]
    project.run(makes(make("1")))
    renamed = project.read("Dockerfile").replace("AS build", "AS builder")
    project.write("Dockerfile", renamed)
    with pytest.raises(ConflictError, match=r"no stage 'build'\. The stages are: builder \(line 2"):
        if on_hand_edit == "overwrite":
            project.run(makes(make(value)), on_hand_edit="overwrite")
        else:
            project.run(makes(make(value)))
    project.run(makes(make(value)), on_hand_edit="keep")
    assert project.read("Dockerfile") == renamed


def test_the_example(tmp_path: Path) -> None:
    shutil.copytree(EXAMPLE, tmp_path / "app")
    project = Project(tmp_path / "app")
    before = project.read("Dockerfile")
    project.assert_idempotent("web", options={"port": 8080, "title": "My app"})
    after = project.read("Dockerfile").splitlines()
    assert [line for line in after if line not in before.splitlines()] == [
        "ARG APP_VERSION=dev",
        "ENV APP_PORT=8080",
        'LABEL org.opencontainers.image.title="My app"',
    ]
    assert "All 3 recorded" in joinwright(project, "status")


def test_keeps_windows_line_endings(project: Project) -> None:
    project.write("Dockerfile", SOURCE.replace("\n", "\r\n"))
    project.run(makes(*(make("1") for make, _ in MAKES)))
    after = project.read("Dockerfile")
    assert after.count("\r\n") == after.count("\n") == SOURCE.count("\n") + 4


def test_stays_out_of_an_unrelated_project(tmp_path: Path) -> None:
    files = {"pyproject.toml": "", "notes.txt": "hi\n", "Dockerfile": "FROM a\nFROM b\n"}
    project = Project(tmp_path, files)
    project.assert_idempotent(
        makes(
            ops.SetKey("pyproject.toml", "tool.x.y", 1),
            ops.ReplaceRegion("notes.txt", "a", "text"),
            ops.ReplaceRegion("Dockerfile", "deps", "RUN x \\\n  y"),
            ops.CreateFile("new.txt", "new\n"),
        )
    )
    assert project.read("notes.txt").startswith("hi\n")
    assert "All 4 recorded files and edits are as joinwright left them" in joinwright(
        project, "status"
    )
