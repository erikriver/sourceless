"""`uv run report`: render results/results.json as results/REPORT.md."""

import json
import sys
from typing import Any

from sourceless.experiment import RESULTS_DIR
from sourceless.runner import OUTCOMES

FAILURES = [outcome for outcome in OUTCOMES if outcome != "pass"]


def render(results: dict[str, Any]) -> str:
    """The Markdown report for one results.json. Nothing in it comes from anywhere else."""
    meta, summary, runs = results["meta"], results["summary"], results["runs"]
    paths = meta["paths"]
    tasks = list(dict.fromkeys(run["task"] for run in runs))
    run_of = {(run["task"], run["path"]): run for run in runs}
    thinking = ", ".join(
        f"{path} {summary[path]['attempts_with_thinking']} of {summary[path]['attempts']}" for path in paths
    )

    lines = [
        "# Results",
        "",
        f"- Model: `{meta['model']}`",
        f"- CPython {meta['python']} (bytecode magic `{meta['bytecode_magic']}`), `bytecode` "
        f"{meta['bytecode_library']}, `anthropic` SDK {meta['anthropic_sdk']}",
        f"- {meta['tasks']} tasks x {len(paths)} paths, at most {meta['max_attempts']} attempts per task and path "
        f"(the first one plus retries that get the failure as feedback), {meta['timeout_seconds']:g} s per candidate",
        f"- Responses in which the model used extended thinking: {thinking}",
        f"- results.json generated: {meta['generated_at']}",
        "",
        "Every number below is computed from `results/results.json`.",
        "",
        "## Summary",
        "",
        *_table(
            [
                "Path",
                "Passed on 1st attempt",
                "Passed after retries",
                "Failed",
                "Input tokens",
                "Output tokens",
                "of which thinking",
                "Mean opcode similarity",
            ],
            [
                [
                    path,
                    f"{summary[path]['passed_first_attempt']}/{summary[path]['tasks']}",
                    f"{summary[path]['passed_after_retries']}/{summary[path]['tasks']}",
                    f"{summary[path]['failed']}/{summary[path]['tasks']}",
                    f"{summary[path]['input_tokens']:,}",
                    f"{summary[path]['output_tokens']:,}",
                    f"{summary[path]['thinking_tokens']:,}",
                    _similarity(summary[path]["mean_opcode_similarity"]),
                ]
                for path in paths
            ],
        ),
        "",
        "## Outcome per task",
        "",
        "A passed task shows the attempt that passed. A failed task shows the failure of its last attempt.",
        "",
        *_table(["Task", *paths], [[task, *(_outcome(run_of[task, path]) for path in paths)] for task in tasks]),
        "",
        "## Failed attempts by category",
        "",
        *_table(
            ["Path", "Attempts", *(failure.replace("_", " ").capitalize() for failure in FAILURES)],
            [
                [path, summary[path]["attempts"], *(summary[path]["failed_attempts"][failure] for failure in FAILURES)]
                for path in paths
            ],
        ),
        "",
        "## Instruction diff against compile() of the reference solution",
        "",
        "Similarity of the opcode sequences (0 to 1) between the last attempt and what `compile()` produces for",
        "the reference solution. It measures distance from the compiler's output, not correctness. `n/a` means the",
        "last attempt never became a code object. The full diffs are in `results/results.json`.",
        "",
        *_table(
            ["Task", *paths],
            [[task, *(_diff(run_of[task, path]["instruction_diff"]) for path in paths)] for task in tasks],
        ),
        "",
    ]
    return "\n".join(lines)


def _table(header: list[str], rows: list[list[Any]]) -> list[str]:
    def line(cells: list[Any]) -> str:
        return "| " + " | ".join(str(cell) for cell in cells) + " |"

    return [line(header), line(["---"] * len(header)), *(line(row) for row in rows)]


def _similarity(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _outcome(run: dict[str, Any]) -> str:
    if run["passed"]:
        return f"pass (attempt {run['attempts_used']})"
    return f"**failed**: {run['failure_category'].replace('_', ' ')}"


def _diff(diff: dict[str, Any] | None) -> str:
    if diff is None:
        return "n/a"
    return _similarity(diff["opcode_similarity"]) + (" (identical)" if diff["identical"] else "")


def main() -> None:
    source = RESULTS_DIR / "results.json"
    if not source.exists():
        sys.exit(f"{source} not found: run `uv run experiment` first.")
    report = RESULTS_DIR / "REPORT.md"
    report.write_text(render(json.loads(source.read_text(encoding="utf-8"))), encoding="utf-8")
    print(f"Wrote {report}")
