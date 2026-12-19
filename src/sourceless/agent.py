"""The attempt loop: ask the model, test its answer and, if it fails, send the failure back and ask again."""

from typing import Any, Protocol

from sourceless import prompts
from sourceless.candidates import InvalidOutput, parse
from sourceless.listing import Listing
from sourceless.llm import Reply
from sourceless.metrics import instruction_diff
from sourceless.runner import DEFAULT_TIMEOUT, RunResult, run_candidate
from sourceless.tasks import Task

MAX_ATTEMPTS = 4  # the first attempt plus up to 3 retries


class Model(Protocol):
    def complete(self, system: str, messages: list[dict[str, str]], tag: str) -> Reply: ...


def solve(task: Task, path: str, llm: Model, reference: Listing, timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """Run one task along one generation path and return the record of every attempt."""
    messages = [{"role": "user", "content": prompts.task_prompt(path, task)}]
    attempts: list[dict[str, Any]] = []
    for number in range(1, MAX_ATTEMPTS + 1):
        reply = llm.complete(prompts.SYSTEM, messages, f"{task.name}/{path}/attempt-{number}")
        result = _evaluate(task, path, reply, timeout)
        attempts.append(
            {
                "attempt": number,
                "outcome": result.outcome,
                "detail": result.detail,
                "tests_passed": result.tests_passed,
                "tests_total": result.tests_total,
                "input_tokens": reply.input_tokens,
                "output_tokens": reply.output_tokens,
                "stop_reason": reply.stop_reason,
                "thinking_blocks": reply.thinking_blocks,
                "thinking_tokens": reply.thinking_tokens,
                "raw_response": reply.raw_file,
                "instructions": result.instructions,
                "instruction_diff": instruction_diff(reference, result.instructions),
            }
        )
        if result.outcome == "pass":
            break
        messages = [
            *messages,
            {"role": "assistant", "content": reply.text or "(empty reply)"},
            {"role": "user", "content": prompts.feedback(result)},
        ]

    last = attempts[-1]
    passed = last["outcome"] == "pass"
    return {
        "task": task.name,
        "path": path,
        "passed": passed,
        "passed_first_attempt": passed and len(attempts) == 1,
        "passed_after_retries": passed and len(attempts) > 1,
        "failure_category": None if passed else last["outcome"],
        "attempts_used": len(attempts),
        "input_tokens": sum(attempt["input_tokens"] for attempt in attempts),
        "output_tokens": sum(attempt["output_tokens"] for attempt in attempts),
        "thinking_tokens": sum(attempt["thinking_tokens"] for attempt in attempts),
        "instruction_diff": last["instruction_diff"],
        "attempts": attempts,
    }


def _evaluate(task: Task, path: str, reply: Reply, timeout: float) -> RunResult:
    def invalid(detail: str) -> RunResult:
        return RunResult("invalid_output", detail, None, 0, len(task.tests))

    if reply.stop_reason == "max_tokens":
        return invalid("The reply was cut off at the max_tokens limit before it was complete.")
    try:
        payload = parse(path, reply.text)
    except InvalidOutput as error:
        return invalid(str(error))
    return run_candidate(path, payload, name=task.name, argcount=task.argcount, tests=task.tests, timeout=timeout)
