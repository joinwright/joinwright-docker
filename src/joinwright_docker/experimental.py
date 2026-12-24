"""Operations to try out. Phase 2 of the plan replaces them, so don't rely on their names."""

import re
from dataclasses import dataclass

from joinwright import Operation
from joinwright.errors import PlanError

__all__ = ["SetEnv"]

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass(frozen=True)
class SetEnv(Operation):
    """Set an environment variable in a Dockerfile with one stage.

    ::

        SetEnv("Dockerfile", "APP_PORT", "8080")

    If the stage doesn't set the variable, ``ENV APP_PORT=8080`` is added right after ``FROM``, so
    that every later instruction sees it. If it has another value, that's a
    :class:`~joinwright.errors.ConflictError`.

    Args:
        path: The Dockerfile, relative to the project root.
        name: The variable's name: letters, digits and ``_``.
        value: The value, exactly as the container should see it. It can't have a ``$``, ``\\``,
            ``"`` or line break yet, which would need escaping.
    """

    path: str
    name: str
    value: str

    def __post_init__(self) -> None:
        where = f"SetEnv {self.path!r}"
        if not isinstance(self.name, str) or not _NAME.fullmatch(self.name):
            raise PlanError(
                f"{where}: name must be letters, digits and '_', not starting with a digit,"
                f" not {self.name!r}"
            )
        if not isinstance(self.value, str):
            raise PlanError(f"{where}: value must be a str, not {self.value!r}")
        if not self.value.isprintable() or any(char in self.value for char in '$\\"'):
            raise PlanError(
                f"{where}: the value of {self.name} can't have '$', '\\', '\"', line breaks or"
                f" control characters yet, as in {self.value!r}"
            )
