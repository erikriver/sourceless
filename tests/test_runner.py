"""The runner executes candidates in a child process and classifies what happened. No LLM involved."""

from typing import Any

import pytest
from fakes import ADD, GCD_PROGRAM, GCD_TESTS, as_raw_fields, compiled, raw_fields

from sourceless.runner import RunResult, run_candidate

ADD_TESTS = [{"args": [1, 2], "expected": 3}, {"args": [-5, 5], "expected": 0}, {"args": [10, 20], "expected": 30}]


def run_source(source: str, tests: list[dict[str, Any]] = ADD_TESTS, name: str = "add", **kwargs: Any) -> RunResult:
    return run_candidate("source", source, name=name, argcount=len(tests[0]["args"]), tests=tests, **kwargs)


def test_correct_source_passes() -> None:
    result = run_source("def add(a, b):\n    return a + b\n")

    assert result.outcome == "pass"
    assert (result.tests_passed, result.tests_total) == (3, 3)


def test_built_candidate_reports_its_instructions() -> None:
    result = run_source("def add(a, b):\n    return a + b\n")

    assert result.instructions is not None
    assert result.instructions[0] == ["RESUME", "0"]
    assert ["BINARY_OP", "+"] in result.instructions
    assert result.instructions[-1] == ["RETURN_VALUE", ""]


def test_wrong_value_is_wrong_result_and_names_the_failing_call() -> None:
    result = run_source("def add(a, b):\n    return a + b + 1\n")

    assert result.outcome == "wrong_result"
    assert "add(1, 2) returned 4, expected 3" in result.detail
    assert (result.tests_passed, result.tests_total) == (0, 3)


def test_tests_keep_running_after_a_failure() -> None:
    result = run_source("def add(a, b):\n    return 3 if a == 1 else a + b + 1\n")

    assert result.outcome == "wrong_result"
    assert (result.tests_passed, result.tests_total) == (1, 3)
    assert "add(-5, 5) returned 1, expected 0" in result.detail


def test_result_of_the_wrong_type_is_wrong_result() -> None:
    tests = [{"args": [2], "expected": True}, {"args": [3], "expected": False}]

    result = run_source("def is_even(n):\n    return 1 - n % 2\n", tests=tests, name="is_even")

    assert result.outcome == "wrong_result"
    assert "is_even(2) returned 1, expected True" in result.detail


def test_exception_in_candidate_is_wrong_result() -> None:
    result = run_source("def add(a, b):\n    return a // 0\n")

    assert result.outcome == "wrong_result"
    assert "add(1, 2) raised ZeroDivisionError" in result.detail


def test_syntax_error_is_invalid_output() -> None:
    result = run_source("def add(a, b)\n    return a + b\n")

    assert result.outcome == "invalid_output"
    assert "SyntaxError" in result.detail
    assert result.instructions is None


def test_source_without_the_function_is_invalid_output() -> None:
    result = run_source("def plus(a, b):\n    return a + b\n")

    assert result.outcome == "invalid_output"
    assert "add" in result.detail


def test_infinite_loop_is_timeout() -> None:
    result = run_source("def add(a, b):\n    while True:\n        pass\n", timeout=1.0)

    assert result.outcome == "timeout"
    assert "add(1, 2)" in result.detail


def test_segfault_is_interpreter_crash_and_the_parent_survives() -> None:
    source = "def add(a, b):\n    import ctypes\n    return ctypes.string_at(0)\n"

    result = run_source(source)

    assert result.outcome == "interpreter_crash"
    assert "SIG" in result.detail
    assert "add(1, 2)" in result.detail


def test_crash_after_some_tests_reports_the_call_that_crashed() -> None:
    source = "def add(a, b):\n    if a == 10:\n        import os\n        os.abort()\n    return a + b\n"

    result = run_source(source)

    assert result.outcome == "interpreter_crash"
    assert "add(10, 20)" in result.detail
    assert result.tests_passed == 2


def test_candidate_printing_does_not_corrupt_the_protocol() -> None:
    result = run_source('def add(a, b):\n    print(\'{"event": "done"}\')\n    return a + b\n')

    assert result.outcome == "pass"


def test_child_does_not_inherit_the_parent_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret-value")
    source = 'def leak(n):\n    import os\n    return len(os.environ.get("ANTHROPIC_API_KEY", "")) + n\n'

    result = run_source(source, tests=[{"args": [0], "expected": 0}], name="leak")

    assert result.outcome == "pass"


def run_assembly(program: dict[str, Any], **kwargs: Any) -> RunResult:
    return run_candidate("assembly", program, name="gcd", argcount=2, tests=GCD_TESTS, **kwargs)


def test_assembled_program_passes() -> None:
    result = run_assembly(GCD_PROGRAM)

    assert result.outcome == "pass", result.detail
    assert ["JUMP_BACKWARD", "to L1"] in result.instructions


def test_program_the_assembler_rejects_is_assembler_error() -> None:
    broken = {**GCD_PROGRAM, "instructions": [*GCD_PROGRAM["instructions"], {"op": "JUMP_FORWARD", "arg": "nowhere"}]}

    result = run_assembly(broken)

    assert result.outcome == "assembler_error"
    assert "undefined label 'nowhere'" in result.detail
    assert result.instructions is None


def test_assembled_bytecode_that_reads_an_unset_local_kills_only_the_worker() -> None:
    # The stack discipline is fine, so the assembler accepts it. But local c is never assigned and LOAD_FAST
    # does not check: BINARY_OP gets a null pointer. CPython does not verify bytecode.
    unset_local = {
        "varnames": ["a", "b", "c"],
        "consts": [],
        "names": [],
        "instructions": [
            {"op": "RESUME", "arg": 0},
            {"op": "LOAD_FAST", "arg": 2},
            {"op": "LOAD_FAST", "arg": 2},
            {"op": "BINARY_OP", "arg": 0},
            {"op": "RETURN_VALUE"},
        ],
    }

    result = run_assembly(unset_local)

    assert result.outcome == "interpreter_crash"
    assert "gcd(48, 18)" in result.detail
    assert result.instructions is not None


LT_TESTS = [{"args": [1, 2], "expected": True}] * 3


def lt_function(compare_argument: int) -> dict[str, Any]:
    """Raw fields of lt(a, b): return a < b, with the given COMPARE_OP argument."""
    units = [("RESUME", 0), ("LOAD_FAST", 0), ("LOAD_FAST", 1), ("COMPARE_OP", compare_argument), ("CACHE", 0)]
    return raw_fields(*units, ("RETURN_VALUE", 0), name="lt")


def test_raw_code_object_with_the_fields_of_compiler_output_passes() -> None:
    result = run_candidate("raw", as_raw_fields(compiled(ADD)), name="add", argcount=2, tests=ADD.tests)

    assert result.outcome == "pass", result.detail
    assert ["BINARY_OP", "+"] in result.instructions


def test_raw_fields_that_cpython_refuses_are_invalid_output() -> None:
    fields = as_raw_fields(compiled(ADD)) | {"co_code": "80"}

    result = run_candidate("raw", fields, name="add", argcount=2, tests=ADD.tests)

    assert result.outcome == "invalid_output"
    assert "co_code is malformed" in result.detail


def test_raw_bytecode_that_pops_an_empty_stack_kills_only_the_worker() -> None:
    fields = raw_fields(("RESUME", 0), *[("POP_TOP", 0)] * 64, ("RETURN_VALUE", 0), name="add")

    result = run_candidate("raw", fields, name="add", argcount=2, tests=ADD.tests)

    assert result.outcome == "interpreter_crash"
    assert result.instructions is not None


def test_raw_compare_op_as_emitted_by_the_compiler_keeps_working() -> None:
    result = run_candidate("raw", lt_function(18), name="lt", argcount=2, tests=LT_TESTS)

    assert result.outcome == "pass", result.detail


def test_raw_compare_op_without_its_mask_bits_works_once_and_then_gives_wrong_results() -> None:
    # 16 is all the dis documentation asks for: "<" with the result coerced to bool. The first call is right.
    # Then the interpreter specializes the instruction to COMPARE_OP_INT, which tests the mask bits.
    result = run_candidate("raw", lt_function(16), name="lt", argcount=2, tests=LT_TESTS)

    assert result.outcome == "wrong_result"
    assert result.tests_passed == 1
    assert "lt(1, 2) returned False, expected True" in result.detail


def test_python_error_inside_the_worker_is_reported_with_the_exception_it_ended_on() -> None:
    # Not a crash of the interpreter proper: the candidate breaks the module the worker reports with.
    source = "def add(a, b):\n    import json\n    json.dumps = None\n    return a + b\n"

    result = run_source(source)

    assert result.outcome == "interpreter_crash"
    assert "exit code 1" in result.detail
    assert "TypeError: 'NoneType' object is not callable" in result.detail
