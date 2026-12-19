"""Child process that builds one candidate and runs its tests.

CPython does not verify bytecode: a malformed code object can crash the interpreter or make it hang. So
everything that touches a generated candidate (building the code object, disassembling it, calling it)
happens here, in a throwaway process. The parent, `sourceless.runner`, only exchanges JSON with it.

Protocol: one JSON job on stdin, then one JSON event per line on stdout, flushed as it happens so the
parent can tell how far the worker got if it dies:

    {"event": "build_error", "message": ...}      the candidate could not be built
    {"event": "built", "instructions": [...]}     the candidate is a function now
    {"event": "test", "index": ..., "passed": ..., "actual": ..., "error": ...}    one per test, in order
    {"event": "done"}                             the worker reached its end
"""

import builtins
import faulthandler
import json
import os
import sys
import types
from collections.abc import Callable
from typing import Any

from sourceless.assembler import assemble
from sourceless.listing import instruction_listing
from sourceless.rawcode import build_raw as code_from_fields

MAX_TEXT = 300  # longest repr or error message reported back


class BuildError(Exception):
    """The candidate could not be turned into a function."""


def build_source(payload: str, name: str, argcount: int) -> types.FunctionType:
    """Path A: compile Python source with compile() and pick the function out of the module namespace."""
    namespace = new_globals()
    exec(compile(payload, "<candidate>", "exec"), namespace)
    function = namespace.get(name)
    if not isinstance(function, types.FunctionType):
        raise BuildError(f"the source does not define a function named {name!r}")
    return function


def build_assembly(payload: dict[str, Any], name: str, argcount: int) -> types.FunctionType:
    """Path B: hand the symbolic instructions to the assembler."""
    return as_function(assemble(payload, name=name, argcount=argcount), name)


def build_raw(payload: dict[str, Any], name: str, argcount: int) -> types.FunctionType:
    """Path C: create the code object from the model's fields as they are."""
    return as_function(code_from_fields(payload), name)


BUILDERS: dict[str, Callable[[Any, str, int], types.FunctionType]] = {
    "source": build_source,
    "assembly": build_assembly,
    "raw": build_raw,
}


def new_globals() -> dict[str, Any]:
    return {"__builtins__": builtins.__dict__, "__name__": "candidate"}


def as_function(code: types.CodeType, name: str) -> types.FunctionType:
    """Wrap a bare code object in a function, bound to its own name like a function defined by source."""
    namespace = new_globals()
    namespace[name] = function = types.FunctionType(code, namespace, name)
    return function


def describe(error: BaseException) -> str:
    """One line for an exception. Never format a traceback here: a candidate's line table may be garbage."""
    try:
        text = f"{type(error).__name__}: {error}"
    except Exception:
        text = type(error).__name__
    return shorten(text)


def shorten(text: str) -> str:
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "..."


def show(value: object) -> str:
    try:
        return shorten(repr(value))
    except Exception as error:  # e.g. an int too large to convert to a string
        return f"<{type(value).__name__} object whose repr() raised {type(error).__name__}>"


def run_test(function: types.FunctionType, test: dict[str, Any]) -> dict[str, Any]:
    expected = test["expected"]
    try:
        actual = function(*test["args"])
        # 1 == True in Python, so compare types too: a task that asks for a bool must get a bool.
        passed = type(actual) is type(expected) and actual == expected
    except BaseException as error:
        return {"passed": False, "actual": None, "error": describe(error)}
    return {"passed": passed, "actual": show(actual), "error": None}


def main() -> None:
    faulthandler.enable()  # on a fatal signal, say so on stderr before dying
    protocol = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)  # whatever the candidate prints must not reach the protocol

    def emit(**event: Any) -> None:
        protocol.write(json.dumps(event) + "\n")
        protocol.flush()

    job = json.loads(sys.stdin.buffer.read())
    try:
        function = BUILDERS[job["path"]](job["payload"], job["name"], job["argcount"])
    except BaseException as error:
        emit(event="build_error", message=describe(error))
    else:
        emit(event="built", instructions=instruction_listing(function.__code__))
        for index, test in enumerate(job["tests"]):
            emit(event="test", index=index, **run_test(function, test))
    emit(event="done")


if __name__ == "__main__":
    main()
