"""What the model is told. The bytecode reference must describe the interpreter that runs the answers."""

import dis
import opcode
import platform

import pytest
from fakes import ADD

from sourceless.prompts import bytecode_reference, task_prompt
from sourceless.rawcode import RAW_FIELDS


@pytest.mark.parametrize("path", ["source", "assembly", "raw"])
def test_every_path_shows_the_spec_and_signature_but_never_the_tests_or_the_reference(path: str) -> None:
    prompt = task_prompt(path, ADD)

    assert ADD.spec in prompt and ADD.signature in prompt
    assert "expected" not in prompt and "return a + b" not in prompt


def test_source_prompt_has_no_bytecode_reference() -> None:
    assert "LOAD_FAST" not in task_prompt("source", ADD)


def test_assembly_prompt_asks_for_bytecode_instead_of_python_source() -> None:
    prompt = task_prompt("assembly", ADD)

    assert "Do not write Python source code" in prompt
    assert bytecode_reference(numeric=False) in prompt


def test_raw_prompt_asks_for_every_code_object_field_and_carries_the_numeric_reference() -> None:
    prompt = task_prompt("raw", ADD)

    assert "Do not write Python source code" in prompt
    assert all(f'"{field}"' in prompt for field in RAW_FIELDS)
    assert bytecode_reference(numeric=True) in prompt


def test_reference_names_the_exact_interpreter() -> None:
    assert f"CPython {platform.python_version()}" in bytecode_reference(numeric=True)


@pytest.mark.parametrize(
    "name", ["RESUME", "LOAD_FAST_BORROW", "TO_BOOL", "BINARY_OP", "POP_JUMP_IF_FALSE", "FOR_ITER"]
)
def test_numeric_reference_gives_opcode_number_and_cache_entries_of_this_interpreter(name: str) -> None:
    line = f"{name} {dis.opmap[name]} {opcode._inline_cache_entries.get(name, 0)}"

    assert line in bytecode_reference(numeric=True).splitlines()


def test_symbolic_reference_lists_instruction_names_without_numbers() -> None:
    lines = bytecode_reference(numeric=False).splitlines()

    assert "BINARY_OP arg" in lines
    assert "RETURN_VALUE" in lines
    assert f"BINARY_OP {dis.opmap['BINARY_OP']} 5" not in lines


@pytest.mark.parametrize("numeric", [True, False])
def test_reference_leaves_out_what_a_program_must_not_contain(numeric: bool) -> None:
    names = {line.split()[0] for line in bytecode_reference(numeric=numeric).splitlines() if line.strip()}

    assert not any(name.startswith("INSTRUMENTED_") for name in names)
    assert "SETUP_FINALLY" not in names  # a pseudo-instruction that only exists inside the compiler
    assert "EXTENDED_ARG" not in names


def test_binary_op_arguments_come_from_the_interpreter() -> None:
    lines = bytecode_reference(numeric=True).splitlines()

    assert "0 +" in lines and "6 %" in lines and "13 +=" in lines


def test_compare_op_arguments_are_the_ones_the_compiler_emits() -> None:
    lines = bytecode_reference(numeric=True).splitlines()

    assert "< 2 18" in lines  # dis shows COMPARE_OP 18 for `if a < b`, and 2 when no bool is needed
    assert "> 132 148" in lines
    assert "== 72 88" in lines
