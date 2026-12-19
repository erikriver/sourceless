"""Turn the model's reply into a candidate payload. Plain text handling: nothing here builds or runs code."""

import json
import re
from collections.abc import Callable
from typing import Any

from sourceless.rawcode import CONSTANTS_FIELD, HEX_FIELDS, INT_FIELDS, NAME_LIST_FIELDS, RAW_FIELDS, TEXT_FIELDS

FENCE = re.compile(r"```[\w+-]*[ \t]*\n(.*?)```", re.DOTALL)


class InvalidOutput(Exception):
    """The reply is not in the format its path asked for."""


def parse(path: str, text: str) -> Any:
    """Extract the candidate for `path` from the model's reply, or raise InvalidOutput."""
    return PARSERS[path](text)


def parse_source(text: str) -> str:
    """Path A: Python source. Whether it compiles is for the worker to find out."""
    return _answer(text)


def parse_assembly(text: str) -> dict[str, Any]:
    """Path B: a JSON program for the assembler. Only its shape is checked here, and unknown keys are dropped."""
    data = _json_object(text)
    instructions = data.get("instructions")
    if not isinstance(instructions, list) or not instructions:
        raise InvalidOutput('"instructions" must be a non-empty list.')
    return {
        "varnames": _strings(data, "varnames"),
        "consts": _constants(data, "consts"),
        "names": _strings(data, "names"),
        "instructions": [_instruction(index, item) for index, item in enumerate(instructions)],
    }


def parse_raw(text: str) -> dict[str, Any]:
    """Path C: every field of a code object. Only the JSON types are checked here, and unknown keys are dropped."""
    data = _json_object(text)
    missing = [name for name in RAW_FIELDS if name not in data]
    if missing:
        raise InvalidOutput(f"The JSON object lacks these code object fields: {', '.join(missing)}.")
    fields: dict[str, Any] = {name: _strings(data, name) for name in NAME_LIST_FIELDS}
    fields[CONSTANTS_FIELD] = _constants(data, CONSTANTS_FIELD)
    for name in INT_FIELDS:
        if isinstance(data[name], bool) or not isinstance(data[name], int):
            raise InvalidOutput(f'"{name}" must be an integer.')
        fields[name] = data[name]
    for name in TEXT_FIELDS:
        if not isinstance(data[name], str):
            raise InvalidOutput(f'"{name}" must be a string.')
        fields[name] = data[name]
    for name in HEX_FIELDS:
        try:
            bytes.fromhex(data[name])
        except (TypeError, ValueError) as error:
            raise InvalidOutput(f'"{name}" is not a valid string of hexadecimal digits: {error}.') from error
        fields[name] = data[name]
    return fields


def _instruction(index: int, item: Any) -> dict[str, Any]:
    if not isinstance(item, dict) or not isinstance(item.get("op"), str):
        raise InvalidOutput(f'instruction {index} must be an object with a string "op".')
    instruction: dict[str, Any] = {"op": item["op"]}
    arg, label = item.get("arg"), item.get("label")
    if arg is not None:
        if isinstance(arg, bool) or not isinstance(arg, (int, str)):
            raise InvalidOutput(f'instruction {index}: "arg" must be an integer or, for a jump, a label name.')
        instruction["arg"] = arg
    if label is not None:
        if not isinstance(label, str):
            raise InvalidOutput(f'instruction {index}: "label" must be a string.')
        instruction["label"] = label
    return instruction


def _json_object(text: str) -> dict[str, Any]:
    try:
        data = json.loads(_answer(text))
    except ValueError as error:
        raise InvalidOutput(f"The reply is not valid JSON: {error}") from error
    if not isinstance(data, dict):
        raise InvalidOutput("The reply must be a single JSON object.")
    return data


def _strings(data: dict[str, Any], key: str) -> list[str]:
    value = data.get(key)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise InvalidOutput(f'"{key}" must be a list of strings.')
    return value


def _constants(data: dict[str, Any], key: str) -> list[Any]:
    value = data.get(key)
    if not isinstance(value, list) or not all(
        item is None or isinstance(item, (bool, int, float, str)) for item in value
    ):
        raise InvalidOutput(f'"{key}" must be a list of numbers, strings, true, false or null.')
    return value


def _answer(text: str) -> str:
    """The last fenced block of the reply, or the whole reply when it has no fenced block."""
    blocks = FENCE.findall(text)
    answer = blocks[-1] if blocks else text.strip()
    if not answer.strip():
        raise InvalidOutput("The reply contains no answer.")
    return answer


PARSERS: dict[str, Callable[[str], Any]] = {"source": parse_source, "assembly": parse_assembly, "raw": parse_raw}
