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
