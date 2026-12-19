"""Parent side of candidate execution: start a worker process, wait with a timeout, classify the outcome.

Nothing in this module builds or executes generated code. See `sourceless.worker` for the child side.
"""

import json
import signal
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sourceless.listing import Listing

OUTCOMES = ("pass", "invalid_output", "assembler_error", "interpreter_crash", "wrong_result", "timeout")
DEFAULT_TIMEOUT = 10.0  # seconds for building one candidate and running all of its tests


@dataclass(frozen=True)
class RunResult:
    outcome: str  # one of OUTCOMES
    detail: str  # what happened, in words; also sent back to the model as feedback
    instructions: Listing | None  # set whenever the candidate became a code object, even if it failed later
    tests_passed: int
    tests_total: int


def run_candidate(
    path: str,
    payload: object,
    *,
    name: str,
    argcount: int,
    tests: Sequence[Mapping[str, Any]],
    timeout: float = DEFAULT_TIMEOUT,
) -> RunResult:
    """Build and test one candidate in a child process and say how it went."""
    job = json.dumps({"path": path, "payload": payload, "name": name, "argcount": argcount, "tests": list(tests)})
    command = [sys.executable, "-I", "-m", "sourceless.worker"]
    try:
        # env={}: the child runs model-written code, so it gets no API key or anything else of ours.
        process = subprocess.run(command, input=job.encode(), capture_output=True, timeout=timeout, env={}, check=False)
    except subprocess.TimeoutExpired as expired:
        stdout, stderr, returncode = expired.stdout or b"", expired.stderr or b"", None
    else:
        stdout, stderr, returncode = process.stdout, process.stderr, process.returncode

    events = _parse_events(stdout)
    built = _first(events, "built")
    build_error = _first(events, "build_error")
    results = [event for event in events if event["event"] == "test"]
    passed = sum(1 for result in results if result["passed"])

    def result(outcome: str, detail: str) -> RunResult:
        return RunResult(outcome, detail, built["instructions"] if built else None, passed, len(tests))

    if built is None:
        doing = "building the candidate"
    elif len(results) < len(tests):
        doing = f"running {_call(name, tests[len(results)]['args'])}"
    else:
        doing = "shutting down after the last test"

    if returncode is None:
        return result("timeout", f"Timed out after {timeout:g} seconds while {doing}.")
    if returncode != 0 or _first(events, "done") is None:
        cause = signal.Signals(-returncode).name if returncode < 0 else f"exit code {returncode}"
        return result("interpreter_crash", f"The Python interpreter died ({cause}) while {doing}.{_hint(stderr)}")
    if build_error is not None:
        return result("assembler_error" if path == "assembly" else "invalid_output", build_error["message"])
    if passed == len(tests):
        return result("pass", f"All {len(tests)} tests passed.")

    index, failure = next((i, r) for i, r in enumerate(results) if not r["passed"])
    call = _call(name, tests[index]["args"])
    if failure["error"] is not None:
        happened = f"{call} raised {failure['error']}"
    else:
        happened = f"{call} returned {failure['actual']}, expected {tests[index]['expected']!r}"
    return result("wrong_result", f"{len(tests) - passed} of {len(tests)} tests failed. First failure: {happened}.")


def _parse_events(stdout: bytes) -> list[dict[str, Any]]:
    events = []
    for line in stdout.decode("utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue  # a line cut short because the worker died while writing it
        if isinstance(event, dict) and "event" in event:
            events.append(event)
    return events


def _first(events: list[dict[str, Any]], kind: str) -> dict[str, Any] | None:
    return next((event for event in events if event["event"] == kind), None)


def _call(name: str, args: Sequence[Any]) -> str:
    return f"{name}({', '.join(repr(arg) for arg in args)})"


def _hint(stderr: bytes) -> str:
    """The line of the dying worker's stderr that names the cause.

    faulthandler leads with it ('Fatal Python error: ...'). A Python traceback ends with it.
    """
    lines = [line.strip() for line in stderr.decode("utf-8", errors="replace").splitlines() if line.strip()]
    if not lines:
        return ""
    return f" stderr: {lines[-1] if lines[0].startswith('Traceback') else lines[0]}"
