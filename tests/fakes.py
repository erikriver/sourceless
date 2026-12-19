"""Stand-ins shared by the tests: a tiny task, a scripted model and hand-made run records."""

import dis
import types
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
        "thinking_tokens": 40 * len(outcomes),
        "instruction_diff": diff,
        "attempts": [{"outcome": outcome, "thinking_blocks": 1, "thinking_tokens": 40} for outcome in outcomes],
    }


# Euclid's algorithm in path B's format, instruction for instruction the same as demo/handmade.py.
GCD_PROGRAM: dict[str, Any] = {
    "varnames": ["a", "b"],
    "consts": [],
    "names": [],
    "instructions": [
        {"op": "RESUME", "arg": 0},
        {"op": "LOAD_FAST", "arg": 1, "label": "loop"},
        {"op": "TO_BOOL"},
        {"op": "POP_JUMP_IF_FALSE", "arg": "done"},
        {"op": "LOAD_FAST", "arg": 1},
        {"op": "LOAD_FAST", "arg": 0},
        {"op": "LOAD_FAST", "arg": 1},
        {"op": "BINARY_OP", "arg": 6},
        {"op": "STORE_FAST", "arg": 1},
        {"op": "STORE_FAST", "arg": 0},
        {"op": "JUMP_BACKWARD", "arg": "loop"},
        {"op": "LOAD_FAST", "arg": 0, "label": "done"},
        {"op": "RETURN_VALUE"},
    ],
}
GCD_TESTS = [{"args": [48, 18], "expected": 6}, {"args": [17, 5], "expected": 1}, {"args": [0, 9], "expected": 9}]


def program(*instructions: dict[str, Any], varnames: tuple[str, ...] = ("a", "b")) -> dict[str, Any]:
    """A path B program with the given instructions and small default tables."""
    return {"varnames": list(varnames), "consts": [10, 20], "names": ["range"], "instructions": list(instructions)}


def as_program(code: types.CodeType) -> dict[str, Any]:
    """Compiler output rewritten in path B's format: real opargs, and labels instead of jump offsets."""
    instructions = [ins for ins in dis.get_instructions(code) if ins.opname != "EXTENDED_ARG"]
    targets = {ins.jump_target for ins in instructions if ins.jump_target is not None}
    items = []
    for ins in instructions:
        item: dict[str, Any] = {"op": ins.opname}
        if ins.jump_target is not None:
            item["arg"] = f"L{ins.jump_target}"
        elif ins.arg is not None:
            item["arg"] = ins.arg
        if ins.offset in targets:
            item["label"] = f"L{ins.offset}"
        items.append(item)
    return {
        "varnames": list(code.co_varnames),
        "consts": list(code.co_consts),
        "names": list(code.co_names),
        "instructions": items,
    }


def compiled(task: Task) -> types.CodeType:
    """The code object compile() produces for a task's reference solution."""
    module = compile(task.reference, "<reference>", "exec")
    return next(c for c in module.co_consts if isinstance(c, types.CodeType) and c.co_name == task.name)


def as_raw_fields(code: types.CodeType) -> dict[str, Any]:
    """Compiler output rewritten in path C's format: every code object field, bytes as hex."""
    return {
        "co_argcount": code.co_argcount,
        "co_posonlyargcount": code.co_posonlyargcount,
        "co_kwonlyargcount": code.co_kwonlyargcount,
        "co_nlocals": code.co_nlocals,
        "co_stacksize": code.co_stacksize,
        "co_flags": code.co_flags,
        "co_code": code.co_code.hex(),
        "co_consts": list(code.co_consts),
        "co_names": list(code.co_names),
        "co_varnames": list(code.co_varnames),
        "co_freevars": list(code.co_freevars),
        "co_cellvars": list(code.co_cellvars),
        "co_filename": code.co_filename,
        "co_name": code.co_name,
        "co_qualname": code.co_qualname,
        "co_firstlineno": code.co_firstlineno,
        "co_linetable": code.co_linetable.hex(),
        "co_exceptiontable": code.co_exceptiontable.hex(),
    }


def raw_fields(*units: tuple[str, int], name: str = "f") -> dict[str, Any]:
    """Path C fields for a function f(a, b) whose bytecode is the given (opname, argument) code units."""
    return {
        "co_argcount": 2,
        "co_posonlyargcount": 0,
        "co_kwonlyargcount": 0,
        "co_nlocals": 2,
        "co_stacksize": 4,
        "co_flags": 3,
        "co_code": bytes(byte for opname, argument in units for byte in (dis.opmap[opname], argument)).hex(),
        "co_consts": [],
        "co_names": [],
        "co_varnames": ["a", "b"],
        "co_freevars": [],
        "co_cellvars": [],
        "co_filename": "<raw>",
        "co_name": name,
        "co_qualname": name,
        "co_firstlineno": 1,
        "co_linetable": "",
        "co_exceptiontable": "",
    }
