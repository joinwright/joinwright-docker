"""The example generator, run by joinwright, which finds the backend as it's installed."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from joinwright import Context, NoOptions, Plan, generator, ops
from joinwright.errors import ConflictError, HandEditError
from joinwright.testing import Project

EXAMPLE = Path(__file__).parent.parent / "examples" / "env"
MANIFEST = ".joinwright/manifest.toml"


@pytest.fixture
def project(tmp_path: Path) -> Project:
    shutil.copytree(EXAMPLE, tmp_path / "app")
    return Project(tmp_path / "app")


def joinwright(project: Project, *args: str) -> str:
    command = [str(Path(sys.executable).parent / "joinwright"), *args]
    done = subprocess.run(command, cwd=project.root, capture_output=True, text=True, check=True)
    return done.stdout + done.stderr


def test_changes_one_line_and_then_nothing(project: Project) -> None:
    before = project.read("Dockerfile")
    project.assert_idempotent("app-port", options={"port": 8080})
    after = project.read("Dockerfile")
    assert after.replace("ENV APP_PORT=8080\n", "") == before
    assert "ENV APP_PORT=8080   ok" in joinwright(project, "status")


def test_keeps_windows_line_endings(project: Project) -> None:
    project.write("Dockerfile", "FROM a\r\nRUN b\r\n")
    project.run("app-port", options={"port": 8080})
    assert project.read("Dockerfile") == "FROM a\r\nENV APP_PORT=8080\r\nRUN b\r\n"


@pytest.mark.parametrize(("port", "error"), [(8080, HandEditError), (9000, ConflictError)])
@pytest.mark.parametrize("on_hand_edit", ["stop", "overwrite"])
def test_never_overwrites_a_hand_edit(
    project: Project, port: int, error: type[ConflictError], on_hand_edit: str
) -> None:
    project.run("app-port", options={"port": 8080})
    project.write("Dockerfile", project.read("Dockerfile").replace("8080", "8081"))
    before = project.read("Dockerfile"), project.read(MANIFEST)
    if on_hand_edit == "overwrite":
        with pytest.raises(ConflictError, match="to 8081"):
            project.run("app-port", options={"port": port}, on_hand_edit="overwrite")
    else:
        with pytest.raises(error, match="to 8081"):
            project.run("app-port", options={"port": port})
    assert (project.read("Dockerfile"), project.read(MANIFEST)) == before


def test_a_new_value_stops_until_joinwright_can_update_it(project: Project) -> None:
    """joinwright 0.2.0 only updates its own operations in place. See Phase 1 in the plan."""
    project.run("app-port", options={"port": 8080})
    with pytest.raises(ConflictError, match="to 8080, not 9000"):
        project.run("app-port", options={"port": 9000})


@generator("other", options=NoOptions)
def other(opts: NoOptions, ctx: Context) -> Plan:
    """Edit files that this package has nothing to do with."""
    return Plan(
        [
            ops.SetKey("pyproject.toml", "tool.x.y", 1),
            ops.ReplaceRegion("notes.txt", "a", "text"),
            ops.ReplaceRegion("Dockerfile", "deps", "RUN x \\\n  y"),
            ops.CreateFile("new.txt", "new\n"),
        ]
    )


def test_stays_out_of_an_unrelated_project(tmp_path: Path) -> None:
    files = {"pyproject.toml": "", "notes.txt": "hi\n", "Dockerfile": "FROM a\nFROM b\n"}
    project = Project(tmp_path, files)
    project.assert_idempotent(other)
    assert project.read("notes.txt").startswith("hi\n")
    assert "All 4 recorded files and edits are as joinwright left them" in joinwright(
        project, "status"
    )
