"""Load the task files: a natural-language spec, a signature, test cases and a reference solution each."""

import ast
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TASKS_DIR = Path("tasks")  # relative to where the commands run: the repository root


@dataclass(frozen=True)
class Task:
    name: str
    signature: str  # e.g. "def gcd(a: int, b: int) -> int"
    spec: str  # what the function must do, in natural language
    reference: str  # Python source of a known-good solution; never shown to the model
    tests: tuple[dict[str, Any], ...]  # {"args": [...], "expected": ...}
    argcount: int


def load_tasks(directory: Path = TASKS_DIR) -> list[Task]:
    """Load every *.toml task in `directory`, in file name order."""
    tasks = [_load(path) for path in sorted(directory.glob("*.toml"))]
    if not tasks:
        raise ValueError(f"no task files found in {directory.resolve()}")
    return tasks


def _load(path: Path) -> Task:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        name, signature = data["name"], data["signature"]
        (function,) = ast.parse(f"{signature}: ...").body
        if not isinstance(function, ast.FunctionDef) or function.name != name:
            raise ValueError(f"the signature does not define a function named {name!r}")
        argcount = len(function.args.args)
        tests = tuple({"args": list(test["args"]), "expected": test["expected"]} for test in data["tests"])
        if not tests or any(len(test["args"]) != argcount for test in tests):
            raise ValueError(f"there must be tests, each with exactly {argcount} argument(s)")
        spec = " ".join(data["spec"].split())  # specs may be wrapped freely in the file
        return Task(name, signature, spec, data["reference"].lstrip("\n"), tests, argcount)
    except (KeyError, ValueError, SyntaxError) as error:  # a TOML syntax error is a ValueError
        raise ValueError(f"{path.name}: {error!r}") from error
