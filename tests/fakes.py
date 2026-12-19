"""Stand-ins shared by the tests: a tiny task, a scripted model and hand-made run records."""

from typing import Any

from sourceless.llm import Reply
from sourceless.tasks import Task

ADD = Task(
    name="add",
    signature="def add(a: int, b: int) -> int",
    spec="Return the sum of a and b.",
    reference="def add(a: int, b: int) -> int:\n    return a + b\n",
    tests=({"args": [1, 2], "expected": 3}, {"args": [-5, 5], "expected": 0}),
    argcount=2,
)
GOOD = "```python\ndef add(a, b):\n    return a + b\n```"
BAD = "```python\ndef add(a, b):\n    return a + b + 1\n```"


class ScriptedModel:
    """Stands in for LLMClient: answers with the next scripted reply and remembers what it was asked."""

    def __init__(self, *texts: str, stop_reason: str = "end_turn") -> None:
        self.texts = list(texts)
        self.stop_reason = stop_reason
        self.calls: list[dict[str, Any]] = []

    def complete(self, system: str, messages: list[dict[str, str]], tag: str) -> Reply:
        self.calls.append({"system": system, "messages": [dict(message) for message in messages], "tag": tag})
        text = self.texts.pop(0) if len(self.texts) > 1 else self.texts[0]
        return Reply(
            text=text,
            input_tokens=100,
            output_tokens=10,
            stop_reason=self.stop_reason,
            thinking_blocks=0,
            thinking_tokens=0,
            raw_file=f"raw/{tag}.json",
        )


def run_record(task: str, path: str, outcomes: list[str], similarity: float | None) -> dict[str, Any]:
    """A run record shaped like the ones `agent.solve` returns, with one attempt per outcome."""
    passed = outcomes[-1] == "pass"
    diff = None if similarity is None else {"opcode_similarity": similarity, "identical": similarity == 1.0}
    return {
        "task": task,
        "path": path,
        "passed": passed,
        "passed_first_attempt": outcomes == ["pass"],
        "passed_after_retries": passed and len(outcomes) > 1,
        "failure_category": None if passed else outcomes[-1],
        "attempts_used": len(outcomes),
        "input_tokens": 100 * len(outcomes),
        "output_tokens": 10 * len(outcomes),
        "instruction_diff": diff,
        "attempts": [{"outcome": outcome, "thinking_blocks": 1, "thinking_tokens": 40} for outcome in outcomes],
    }
