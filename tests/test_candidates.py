"""Parsing the model's reply into a candidate is plain text handling and happens in the parent."""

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
