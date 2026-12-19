"""Turn the model's reply into a candidate payload. Plain text handling: nothing here builds or runs code."""

import re
from collections.abc import Callable
from typing import Any

FENCE = re.compile(r"```[\w+-]*[ \t]*\n(.*?)```", re.DOTALL)


class InvalidOutput(Exception):
    """The reply is not in the format its path asked for."""


def parse(path: str, text: str) -> Any:
    """Extract the candidate for `path` from the model's reply, or raise InvalidOutput."""
    return PARSERS[path](text)


def parse_source(text: str) -> str:
    """Path A: Python source. Whether it compiles is for the worker to find out."""
    return _answer(text)


def _answer(text: str) -> str:
    """The last fenced block of the reply, or the whole reply when it has no fenced block."""
    blocks = FENCE.findall(text)
    answer = blocks[-1] if blocks else text.strip()
    if not answer.strip():
        raise InvalidOutput("The reply contains no answer.")
    return answer


PARSERS: dict[str, Callable[[str], Any]] = {"source": parse_source}
