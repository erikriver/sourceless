"""Parsing the model's reply into a candidate is plain text handling and happens in the parent."""

import json

import pytest

from sourceless.candidates import InvalidOutput, parse


def test_source_is_taken_from_the_fenced_block() -> None:
    reply = "Here you go:\n```python\ndef add(a, b):\n    return a + b\n```\nDone."

    assert parse("source", reply) == "def add(a, b):\n    return a + b\n"


def test_reply_without_a_fence_is_used_whole() -> None:
    assert parse("source", "def add(a, b):\n    return a + b") == "def add(a, b):\n    return a + b"


def test_last_fenced_block_wins_when_the_model_revises_itself() -> None:
    reply = (
        "```python\ndef add(a, b):\n    return a - b\n```\n"
        "Wait, fixed:\n"
        "```python\ndef add(a, b):\n    return a + b\n```"
    )

    assert parse("source", reply) == "def add(a, b):\n    return a + b\n"


def test_empty_reply_is_invalid_output() -> None:
    with pytest.raises(InvalidOutput):
        parse("source", "  \n")


PROGRAM = {
    "varnames": ["a", "b"],
    "consts": [None, -1, True, 2.5, "x"],
    "names": ["range"],
    "instructions": [
        {"op": "RESUME", "arg": 0},
        {"op": "LOAD_FAST", "arg": 0, "label": "top"},
        {"op": "JUMP_BACKWARD", "arg": "top"},
        {"op": "RETURN_VALUE"},
    ],
}


def as_reply(candidate: object) -> str:
    return f"```json\n{json.dumps(candidate)}\n```"


def without(candidate: dict, key: str) -> dict:
    return {k: v for k, v in candidate.items() if k != key}


def test_assembly_program_is_read_from_the_fenced_json() -> None:
    assert parse("assembly", as_reply(PROGRAM)) == PROGRAM


def test_assembly_program_is_read_from_bare_json() -> None:
    assert parse("assembly", json.dumps(PROGRAM)) == PROGRAM


def test_unknown_keys_such_as_comments_are_dropped() -> None:
    noisy = {**PROGRAM, "notes": "hi", "instructions": [{"op": "RETURN_VALUE", "comment": "done"}]}

    assert parse("assembly", as_reply(noisy))["instructions"] == [{"op": "RETURN_VALUE"}]
    assert "notes" not in parse("assembly", as_reply(noisy))


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ("```json\n{not json}\n```", "JSON"),
        (as_reply([1, 2]), "JSON object"),
        (as_reply(without(PROGRAM, "consts")), "consts"),
        (as_reply({**PROGRAM, "varnames": ["a", 1]}), "varnames"),
        (as_reply({**PROGRAM, "names": "range"}), "names"),
        (as_reply({**PROGRAM, "consts": [[1, 2]]}), "consts"),
        (as_reply({**PROGRAM, "instructions": []}), "instructions"),
        (as_reply({**PROGRAM, "instructions": ["RETURN_VALUE"]}), "instruction 0"),
        (as_reply({**PROGRAM, "instructions": [{"arg": 0}]}), "instruction 0"),
        (as_reply({**PROGRAM, "instructions": [{"op": "LOAD_FAST", "arg": 1.5}]}), "instruction 0"),
        (as_reply({**PROGRAM, "instructions": [{"op": "LOAD_FAST", "arg": True}]}), "instruction 0"),
        (as_reply({**PROGRAM, "instructions": [{"op": "LOAD_FAST", "arg": 0, "label": 7}]}), "instruction 0"),
    ],
    ids=[
        "not JSON",
        "not an object",
        "missing table",
        "variable name that is not a string",
        "names that is not a list",
        "nested constant",
        "no instructions",
        "instruction that is not an object",
        "instruction without op",
        "fractional arg",
        "boolean arg",
        "label that is not a string",
    ],
)
def test_malformed_assembly_reply_is_invalid_output(reply: str, message: str) -> None:
    with pytest.raises(InvalidOutput, match=message):
        parse("assembly", reply)


RAW = {
    "co_argcount": 2,
    "co_posonlyargcount": 0,
    "co_kwonlyargcount": 0,
    "co_nlocals": 2,
    "co_stacksize": 2,
    "co_flags": 3,
    "co_code": "8000 5600 2300",
    "co_consts": [None, 7],
    "co_names": ["range"],
    "co_varnames": ["a", "b"],
    "co_freevars": [],
    "co_cellvars": [],
    "co_filename": "<raw>",
    "co_name": "f",
    "co_qualname": "f",
    "co_firstlineno": 1,
    "co_linetable": "",
    "co_exceptiontable": "",
}


def test_raw_fields_are_read_from_the_fenced_json() -> None:
    assert parse("raw", as_reply(RAW)) == RAW


def test_unknown_raw_keys_are_dropped() -> None:
    assert parse("raw", as_reply({**RAW, "co_lnotab": "00", "comment": "hi"})) == RAW


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ("no json here", "JSON"),
        (as_reply(without(RAW, "co_stacksize")), "co_stacksize"),
        (as_reply({**RAW, "co_code": "80zz"}), "co_code"),
        (as_reply({**RAW, "co_code": [128, 0]}), "co_code"),
        (as_reply({**RAW, "co_argcount": "2"}), "co_argcount"),
        (as_reply({**RAW, "co_flags": True}), "co_flags"),
        (as_reply({**RAW, "co_names": [1]}), "co_names"),
        (as_reply({**RAW, "co_consts": [[1, 2]]}), "co_consts"),
        (as_reply({**RAW, "co_name": None}), "co_name"),
    ],
    ids=[
        "not JSON",
        "missing field",
        "co_code that is not hexadecimal",
        "co_code that is not a string",
        "number given as a string",
        "boolean where an integer belongs",
        "name that is not a string",
        "nested constant",
        "missing text",
    ],
)
def test_malformed_raw_reply_is_invalid_output(reply: str, message: str) -> None:
    with pytest.raises(InvalidOutput, match=message):
        parse("raw", reply)


def test_rejected_hex_string_comes_with_the_reason_python_gives() -> None:
    with pytest.raises(InvalidOutput, match='"co_code" .* even number of hexadecimal digits'):
        parse("raw", as_reply({**RAW, "co_code": "800"}))
    with pytest.raises(InvalidOutput, match='"co_linetable" .* non-hexadecimal number found'):
        parse("raw", as_reply({**RAW, "co_linetable": "8000 5 600"}))
