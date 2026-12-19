"""`uv run experiment`: run every task along every generation path and write results/results.json."""

import importlib.metadata
import importlib.util
import json
import os
import platform
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sourceless.agent import MAX_ATTEMPTS, Model, solve
from sourceless.llm import MAX_TOKENS, LLMClient
from sourceless.metrics import reference_listing, summarize
from sourceless.runner import DEFAULT_TIMEOUT
from sourceless.tasks import Task, load_tasks

PATHS = ("source", "assembly", "raw")
RESULTS_DIR = Path("results")  # relative to where the command runs: the repository root


def run_experiment(model: str, tasks: list[Task], llm: Model, paths: Sequence[str] = PATHS) -> dict[str, Any]:
    """Solve every task along every path and return everything that ends up in results.json."""
    runs = []
    for task in tasks:
        reference = reference_listing(task)
        for path in paths:
            run = solve(task, path, llm, reference)
            runs.append(run)
            status = (
                f"passed on attempt {run['attempts_used']}" if run["passed"] else f"failed: {run['failure_category']}"
            )
            print(f"{task.name:14} {path:9} {status}", flush=True)
    meta = {
        "model": model,
        "python": platform.python_version(),
        "bytecode_magic": importlib.util.MAGIC_NUMBER.hex(),
        "platform": platform.platform(),
        "anthropic_sdk": importlib.metadata.version("anthropic"),
        "bytecode_library": importlib.metadata.version("bytecode"),
        "tasks": len(tasks),
        "paths": list(paths),
        "max_attempts": MAX_ATTEMPTS,
        "timeout_seconds": DEFAULT_TIMEOUT,
        "max_tokens": MAX_TOKENS,
        "thinking": "model default (the parameter is not sent)",
        # When this file was computed. A run answered from results/raw gets a new time here.
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    return {"meta": meta, "summary": summarize(runs), "runs": runs}


def main() -> None:
    model = os.environ.get("MODEL")
    if not model:
        sys.exit("Set MODEL to the Anthropic model to test, and ANTHROPIC_API_KEY to be able to call it.")
    results = run_experiment(model, load_tasks(), LLMClient(model, RESULTS_DIR / "raw"))
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {RESULTS_DIR / 'results.json'}")
