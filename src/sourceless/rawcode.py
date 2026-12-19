"""Path C: a code object from fields given one by one, with no assembler in between.

The fields are the keyword arguments that `code.replace()` accepts in CPython 3.14: all of a code object.
JSON has no bytes and no tuples, so byte strings travel as hexadecimal text and tuples as lists.
"""

import types
from collections.abc import Mapping
from typing import Any

INT_FIELDS = (
    "co_argcount",
    "co_posonlyargcount",
    "co_kwonlyargcount",
    "co_nlocals",
    "co_stacksize",
    "co_flags",
    "co_firstlineno",
)
HEX_FIELDS = ("co_code", "co_linetable", "co_exceptiontable")
NAME_LIST_FIELDS = ("co_names", "co_varnames", "co_freevars", "co_cellvars")
TEXT_FIELDS = ("co_filename", "co_name", "co_qualname")
CONSTANTS_FIELD = "co_consts"
RAW_FIELDS = (*INT_FIELDS, *HEX_FIELDS, *NAME_LIST_FIELDS, *TEXT_FIELDS, CONSTANTS_FIELD)


def _template() -> None:
    """Only its code object is used, as the thing to call replace() on. Every field of it gets replaced."""


def build_raw(fields: Mapping[str, Any]) -> types.CodeType:
    """Create the code object that `fields` describes, exactly as given.

    Nothing is checked or repaired here. CPython's own checks in replace() raise ValueError or TypeError
    for some inconsistencies; it does not look at the bytecode.
    """
    values: dict[str, Any] = {name: fields[name] for name in (*INT_FIELDS, *TEXT_FIELDS)}
    values.update({name: bytes.fromhex(fields[name]) for name in HEX_FIELDS})
    values.update({name: tuple(fields[name]) for name in (*NAME_LIST_FIELDS, CONSTANTS_FIELD)})
    return _template.__code__.replace(**values)
