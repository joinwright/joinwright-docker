"""What a generator can do to a Dockerfile.

::

    from joinwright_docker.ops import LAST, set_env

    Plan([set_env("Dockerfile", "APP_PORT", "8080", stage=LAST)])

**Which stage:** ``stage`` is its name, or :data:`LAST` for the last one, which Docker builds by
default. Without it, the file can have only one, and the run stops if there are more. Use the name
if the stage has one: ``LAST`` means another stage once somebody adds one below it.

**The value** is what the container sees, so spaces, quotes and backslashes are escaped for you. It
can't have a ``$`` yet.
"""

from joinwright.ops import SetKey

from joinwright_docker import _values

__all__ = ["GLOBAL", "LAST", "set_arg", "set_env", "set_label"]

LAST = _values.LAST
"""The last stage of the file."""

GLOBAL = _values.GLOBAL
"""The part before the first ``FROM``, for :func:`set_arg`."""


def set_env(path: str, name: str, value: str, stage: str | None = None) -> SetKey:
    """Set an environment variable, such as ``ENV APP_PORT=8080``.

    A new one goes at the top of the stage, below the ``ENV`` and ``ARG`` lines that are there. One
    with another value is a :class:`~joinwright.errors.ConflictError`, and so is an ``ARG`` with
    that name, which ``ENV`` would override.
    """
    return _set(path, "ENV", name, value, stage)


def set_arg(path: str, name: str, default: str, stage: str | None = None) -> SetKey:
    """Set a build argument with a default, such as ``ARG VERSION=dev``.

    A new one goes where :func:`set_env` puts a variable. With ``stage=GLOBAL``, it goes above the
    first ``FROM``, where only ``FROM`` lines see it. One with another default, or none, is a
    :class:`~joinwright.errors.ConflictError`.
    """
    return _set(path, "ARG", name, default, stage)


def set_label(path: str, name: str, value: str, stage: str | None = None) -> SetKey:
    """Set a label, such as ``LABEL org.opencontainers.image.title="My app"``.

    A new one goes at the end of the stage, where it doesn't undo Docker's build cache. One with
    another value is a :class:`~joinwright.errors.ConflictError`.
    """
    return _set(path, "LABEL", name, value, stage)


def _set(path: str, keyword: str, name: str, value: str, stage: str | None) -> SetKey:
    op = SetKey(path, _values.key(stage, keyword, name), value)
    _values.check(op)
    return op
