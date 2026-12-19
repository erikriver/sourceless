"""Measurements derived from the attempts: instruction diff against the reference, and per-path totals."""

import difflib
import types
from typing import Any

from sourceless.listing import Listing, instruction_listing
from sourceless.runner import OUTCOMES
from sourceless.tasks import Task


def reference_listing(task: Task) -> Listing:
    """The instructions compile() produces for the task's reference solution."""
    module = compile(task.reference, f"<reference {task.name}>", "exec")
    code = next(c for c in module.co_consts if isinstance(c, types.CodeType) and c.co_name == task.name)
    return instruction_listing(code)


def instruction_diff(reference: Listing, candidate: Listing | None) -> dict[str, Any] | None:
    """Compare a candidate's instructions with the reference's. None if the candidate was never built.

    `opcode_similarity` is difflib's ratio over the opcode names only, so the model's choice of variable
    names does not count. It measures distance from the compiler's output, not correctness.
    """
    if candidate is None:
        return None
    opcodes = difflib.SequenceMatcher(None, [op for op, _ in reference], [op for op, _ in candidate], autojunk=False)
    lines = difflib.unified_diff(_lines(reference), _lines(candidate), lineterm="", n=0)
    return {
        "reference_instructions": len(reference),
        "candidate_instructions": len(candidate),
        "opcode_similarity": round(opcodes.ratio(), 3),
        "identical": reference == candidate,
        "diff": [line for line in lines if not line.startswith(("---", "+++", "@@"))],  # -reference +candidate
    }


def _lines(listing: Listing) -> list[str]:
    return [f"{opname} {argument}".strip() for opname, argument in listing]


def summarize(runs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Totals per generation path over all tasks."""
    summary: dict[str, dict[str, Any]] = {}
    for path in dict.fromkeys(run["path"] for run in runs):
        of_path = [run for run in runs if run["path"] == path]
        attempts = [attempt for run in of_path for attempt in run["attempts"]]
        similarities = [run["instruction_diff"]["opcode_similarity"] for run in of_path if run["instruction_diff"]]
        summary[path] = {
            "tasks": len(of_path),
            "passed_first_attempt": sum(run["passed_first_attempt"] for run in of_path),
            "passed_after_retries": sum(run["passed_after_retries"] for run in of_path),
            "failed": sum(not run["passed"] for run in of_path),
            "input_tokens": sum(run["input_tokens"] for run in of_path),
            "output_tokens": sum(run["output_tokens"] for run in of_path),
            "thinking_tokens": sum(run["thinking_tokens"] for run in of_path),  # already part of output_tokens
            "mean_opcode_similarity": round(sum(similarities) / len(similarities), 3) if similarities else None,
            "attempts": len(attempts),
            "attempts_with_thinking": sum(
                attempt["thinking_blocks"] > 0 or attempt["thinking_tokens"] > 0 for attempt in attempts
            ),
            "failed_attempts": {
                outcome: sum(attempt["outcome"] == outcome for attempt in attempts)
                for outcome in OUTCOMES
                if outcome != "pass"
            },
        }
    return summary
