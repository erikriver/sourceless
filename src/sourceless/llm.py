"""The only module that talks to the model. Every request and raw response is kept on disk."""

import functools
import hashlib
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anthropic

MAX_TOKENS = 16_000  # per reply; thinking tokens, if the model thinks by default, count towards it

Send = Callable[[dict[str, Any]], dict[str, Any]]  # request -> raw response, both plain JSON data


@dataclass(frozen=True)
class Reply:
    text: str  # the text blocks of the response, concatenated
    input_tokens: int
    output_tokens: int
    stop_reason: str | None
    thinking_blocks: int  # how many thinking blocks came with the response
    thinking_tokens: int  # output tokens the API reports as spent on thinking
    raw_file: str  # where the request and the raw response are stored


class LLMClient:
    """Sends conversations to one model and stores each exchange under `raw_dir`.

    The file name contains a hash of the full request, so asking the same thing again is answered from disk.
    That is what lets the experiment be re-analysed without calling the model.
    """

    def __init__(self, model: str, raw_dir: Path, send: Send | None = None) -> None:
        self.model = model
        self.raw_dir = raw_dir
        self._send = send or send_to_anthropic

    def complete(self, system: str, messages: list[dict[str, str]], tag: str) -> Reply:
        """Return the model's reply to `messages`. `tag` names the exchange, e.g. 'gcd/raw/attempt-2'."""
        # No sampling parameters: the SDK no longer accepts them. No `thinking` either: the model's default.
        request = {"model": self.model, "max_tokens": MAX_TOKENS, "system": system, "messages": messages}
        digest = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()[:12]
        raw_file = self.raw_dir / f"{tag}-{digest}.json"
        if raw_file.exists():
            response = json.loads(raw_file.read_text(encoding="utf-8"))["response"]
        else:
            response = self._send(request)
            raw_file.parent.mkdir(parents=True, exist_ok=True)
            raw_file.write_text(json.dumps({"request": request, "response": response}, indent=2), encoding="utf-8")

        content = response.get("content") or []
        usage = response.get("usage") or {}
        return Reply(
            text="".join(block.get("text", "") for block in content if block.get("type") == "text"),
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            stop_reason=response.get("stop_reason"),
            thinking_blocks=sum(1 for block in content if block.get("type") in ("thinking", "redacted_thinking")),
            thinking_tokens=(usage.get("output_tokens_details") or {}).get("thinking_tokens", 0),
            raw_file=str(raw_file),
        )


def send_to_anthropic(request: dict[str, Any]) -> dict[str, Any]:
    """Call the Anthropic Messages API and return the response as plain JSON data."""
    return _client().messages.create(**request).model_dump(mode="json")


@functools.cache
def _client() -> anthropic.Anthropic:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set, and this request is not stored in results/raw.")
    return anthropic.Anthropic(api_key=api_key, max_retries=5)
