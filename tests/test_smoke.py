"""The package can be imported and run. Replace this with real tests."""

import pytest

from joinwright_docker import main


def test_main_prints_something(capsys: pytest.CaptureFixture[str]) -> None:
    main()
    assert capsys.readouterr().out
