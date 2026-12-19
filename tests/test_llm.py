"""The LLM client is tested with a fake transport: no network, no API key."""

import json
from pathlib import Path
from typing import Any

from sourceless.llm import MAX_TOKENS, LLMClient

RESPONSE = {
    "content": [{"type": "thinking", "thinking": "hmm"}, {"type": "text", "text": "hello"}],
    "stop_reason": "end_turn",
    "usage": {"input_tokens": 11, "output_tokens": 7, "output_tokens_details": {"thinking_tokens": 5}},
}
MESSAGES = [{"role": "user", "content": "hi"}]


class FakeTransport:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request: dict[str, Any]) -> dict[str, Any]:
        self.requests.append(request)
        return RESPONSE


def test_reply_exposes_text_tokens_and_thinking(tmp_path: Path) -> None:
    reply = LLMClient("some-model", tmp_path, send=FakeTransport()).complete(
        "be brief", MESSAGES, "gcd/source/attempt-1"
    )

    assert reply.text == "hello"
    assert (reply.input_tokens, reply.output_tokens) == (11, 7)
    assert reply.stop_reason == "end_turn"
    assert (reply.thinking_blocks, reply.thinking_tokens) == (1, 5)


def test_response_without_thinking_details_counts_zero_thinking_tokens(tmp_path: Path) -> None:
    response = {"content": [{"type": "text", "text": "hello"}], "usage": {"input_tokens": 1, "output_tokens": 1}}

    reply = LLMClient("some-model", tmp_path, send=lambda request: response).complete(
        "s", MESSAGES, "t/source/attempt-1"
    )

    assert (reply.thinking_blocks, reply.thinking_tokens) == (0, 0)


def test_request_carries_model_system_and_messages(tmp_path: Path) -> None:
    transport = FakeTransport()

    LLMClient("some-model", tmp_path, send=transport).complete("be brief", MESSAGES, "gcd/source/attempt-1")

    assert transport.requests == [
        {"model": "some-model", "max_tokens": MAX_TOKENS, "system": "be brief", "messages": MESSAGES}
    ]


def test_request_and_raw_response_are_saved_to_disk(tmp_path: Path) -> None:
    reply = LLMClient("some-model", tmp_path, send=FakeTransport()).complete(
        "be brief", MESSAGES, "gcd/source/attempt-1"
    )

    saved = json.loads(Path(reply.raw_file).read_text())
    assert Path(reply.raw_file).parent == tmp_path / "gcd" / "source"
    assert saved["response"] == RESPONSE
    assert saved["request"]["messages"] == MESSAGES


def test_identical_request_is_answered_from_disk_without_calling_the_model(tmp_path: Path) -> None:
    transport = FakeTransport()
    LLMClient("some-model", tmp_path, send=transport).complete("be brief", MESSAGES, "gcd/source/attempt-1")

    again = LLMClient("some-model", tmp_path, send=transport).complete("be brief", MESSAGES, "gcd/source/attempt-1")

    assert len(transport.requests) == 1
    assert again.text == "hello"


def test_different_conversation_is_a_new_request(tmp_path: Path) -> None:
    transport = FakeTransport()
    client = LLMClient("some-model", tmp_path, send=transport)
    client.complete("be brief", MESSAGES, "gcd/source/attempt-1")

    client.complete("be brief", [{"role": "user", "content": "something else"}], "gcd/source/attempt-1")

    assert len(transport.requests) == 2
    assert len(list((tmp_path / "gcd" / "source").glob("*.json"))) == 2
