"""The runtime half: decorators that record what was declared and check requires/ensures."""

import functools
import inspect
from collections.abc import Callable


class ContractError(AssertionError):
    """A `requires` or `ensures` condition was false when the function ran."""


def _declared(func: Callable) -> Callable:
    """Wrap func once; later decorators add to the same record."""
    if hasattr(func, "__pact__"):
        return func

    signature = inspect.signature(func)
    record = {"intent": "", "effects": None, "requires": [], "ensures": []}

    @functools.wraps(func)
    def checked(*args, **kwargs):
        if not record["requires"] and not record["ensures"]:
            return func(*args, **kwargs)

        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        values = dict(bound.arguments)

        for condition, text in record["requires"]:
            _verify("requires", func, condition, text, values)

        result = func(*args, **kwargs)
        values["result"] = result

        for condition, text in record["ensures"]:
            _verify("ensures", func, condition, text, values)

        return result

    checked.__pact__ = record

    return checked


def _verify(kind: str, func: Callable, condition: Callable, text: str, values: dict) -> None:
    names = inspect.signature(condition).parameters
    given = {name: values[name] for name in names}

    if not condition(**given):
        shown = ", ".join(f"{name}={value!r}" for name, value in given.items())
        raise ContractError(f"{func.__qualname__}() {kind} {text or _source(condition)} "
                            f"[{shown}]")


def _source(condition: Callable) -> str:
    try:
        return inspect.getsource(condition).strip()
    except (OSError, TypeError):
        return "a condition that was false"


def intent(text: str) -> Callable:
    """Why the function is the way it is. Recorded, never checked."""
    def decorate(func: Callable) -> Callable:
        func = _declared(func)
        func.__pact__["intent"] = text

        return func

    return decorate


def effects(*names: str) -> Callable:
    """What the function touches outside its arguments; `effects()` means nothing at all."""
    def decorate(func: Callable) -> Callable:
        func = _declared(func)
        func.__pact__["effects"] = names

        return func

    return decorate


def requires(condition: Callable[..., bool], text: str = "") -> Callable:
    """Checked before every call. The lambda names the arguments it needs."""
    def decorate(func: Callable) -> Callable:
        func = _declared(func)
        func.__pact__["requires"].insert(0, (condition, text))

        return func

    return decorate


def ensures(condition: Callable[..., bool], text: str = "") -> Callable:
    """Checked after every call; `result` is the return value."""
    def decorate(func: Callable) -> Callable:
        func = _declared(func)
        func.__pact__["ensures"].insert(0, (condition, text))

        return func

    return decorate
