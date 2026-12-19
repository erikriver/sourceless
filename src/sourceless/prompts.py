"""Everything the model is told: the task prompt of each path and the feedback after a failed attempt."""

import platform

from sourceless.runner import RunResult
from sourceless.tasks import Task

PYTHON = platform.python_version()

SYSTEM = (
    "You are the subject of an experiment that measures whether a language model can produce a working "
    f"CPython {PYTHON} function in a prescribed output format. Follow the requested format exactly."
)

RULES = (
    "The function must be pure and use only arithmetic, comparisons, conditionals and loops: no imports, "
    "exceptions, closures, generators, classes or recursion. The only built-in function it may call is range."
)

FORMATS = {
    "source": (
        "Output format: Python source code. Reply with exactly one fenced code block that contains the "
        "complete function definition, and nothing else."
    ),
}


def task_prompt(path: str, task: Task) -> str:
    """The first message of a conversation. The model sees the spec and the signature, never the tests."""
    return (
        f"Implement this function for CPython {PYTHON}.\n\n"
        f"Signature: {task.signature}\n"
        f"Task: {task.spec}\n\n"
        f"{RULES}\n\n"
        f"{FORMATS[path]}"
    )


def feedback(result: RunResult) -> str:
    """What the model is told after a failed attempt."""
    return (
        f"That answer failed: {result.outcome.replace('_', ' ')}.\n"
        f"{result.detail}\n\n"
        "Send a corrected answer in the same output format."
    )
