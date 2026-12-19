"""Path B's assembler: symbolic instructions in, code object out. Nothing assembled is executed here."""

import dis
import importlib.util
import types
from pathlib import Path
from typing import Any

import pytest
from fakes import GCD_PROGRAM, as_program, compiled, program

from sourceless.assembler import BACKWARD_JUMPS, AssemblerError, assemble
from sourceless.listing import instruction_listing
from sourceless.tasks import Task, load_tasks

ROOT = Path(__file__).resolve().parents[1]
TASKS = load_tasks(ROOT / "tasks")

RESUME = {"op": "RESUME", "arg": 0}
RETURN_A = [{"op": "LOAD_FAST", "arg": 0}, {"op": "RETURN_VALUE"}]


def handmade_demo_code() -> types.CodeType:
    spec = importlib.util.spec_from_file_location("handmade", ROOT / "demo" / "handmade.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.code


def assemble_ab(*instructions: dict[str, Any], **tables: Any) -> types.CodeType:
    return assemble(program(*instructions, **tables), name="f", argcount=2)


def test_jumps_and_cache_entries_match_the_code_object_built_by_hand_in_the_demo() -> None:
    code = assemble(GCD_PROGRAM, name="gcd", argcount=2)

    assert code.co_code == handmade_demo_code().co_code


def test_code_object_fields_describe_a_plain_function() -> None:
    code = assemble(GCD_PROGRAM, name="gcd", argcount=2)

    assert (code.co_name, code.co_argcount, code.co_varnames) == ("gcd", 2, ("a", "b"))
    assert code.co_stacksize == 3
    assert code.co_flags == 3  # CO_OPTIMIZED | CO_NEWLOCALS


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.name)
def test_compiler_output_survives_being_reassembled(task: Task) -> None:
    reference = compiled(task)

    code = assemble(as_program(reference), name=task.name, argcount=task.argcount)

    assert instruction_listing(code) == instruction_listing(reference)
    assert len(code.co_code) == len(reference.co_code)
    assert code.co_stacksize == reference.co_stacksize


def test_arguments_index_the_tables_of_the_program() -> None:
    code = assemble_ab(
        RESUME,
        {"op": "LOAD_GLOBAL", "arg": 1},  # names[0] with the low bit set: also push NULL
        {"op": "LOAD_CONST", "arg": 1},
        {"op": "CALL", "arg": 1},
        {"op": "STORE_FAST", "arg": 2},
        {"op": "LOAD_FAST_LOAD_FAST", "arg": 0x21},  # locals 2 and 1
        {"op": "BINARY_OP", "arg": 0},
        {"op": "RETURN_VALUE"},
        varnames=("a", "b", "c"),
    )

    assert instruction_listing(code)[1:6] == [
        ["LOAD_GLOBAL", "range + NULL"],
        ["LOAD_CONST", "20"],
        ["CALL", "1"],
        ["STORE_FAST", "c"],
        ["LOAD_FAST_LOAD_FAST", "c, b"],
    ]


def test_compare_op_gets_the_mask_bits_the_specialized_interpreter_needs() -> None:
    # 16 is "<, coerced to bool" as documented in dis. The compiler emits 18: the low bits are a mask that
    # specialized COMPARE_OP variants rely on. The bytecode library fills it in.
    code = assemble_ab(
        RESUME, {"op": "LOAD_FAST_LOAD_FAST", "arg": 0x01}, {"op": "COMPARE_OP", "arg": 16}, {"op": "RETURN_VALUE"}
    )

    compare = next(ins for ins in dis.get_instructions(code) if ins.opname == "COMPARE_OP")
    assert (compare.arg, compare.argrepr) == (18, "bool(<)")


def test_zero_or_null_argument_on_an_instruction_without_argument_is_ignored() -> None:
    code = assemble_ab(RESUME, {"op": "LOAD_FAST", "arg": 0}, {"op": "RETURN_VALUE", "arg": 0})

    assert instruction_listing(code)[-1] == ["RETURN_VALUE", ""]
    assert (
        assemble_ab(RESUME, {"op": "LOAD_FAST", "arg": 0}, {"op": "RETURN_VALUE", "arg": None}).co_code == code.co_code
    )


def test_backward_jump_set_agrees_with_the_interpreter() -> None:
    for number in dis.hasjump:
        name = dis.opname[number]
        assert (name in BACKWARD_JUMPS) == dis._is_backward_jump(number), name


@pytest.mark.parametrize(
    ("instructions", "message"),
    [
        ([RESUME, {"op": "LOAD_FASTEST", "arg": 0}, *RETURN_A], "LOAD_FASTEST"),
        ([RESUME, {"op": "JUMP_FORWARD", "arg": "nowhere"}, *RETURN_A], "undefined label 'nowhere'"),
        ([{**RESUME, "label": "x"}, {"op": "LOAD_FAST", "arg": 0, "label": "x"}, {"op": "RETURN_VALUE"}], "label 'x'"),
        ([RESUME, {"op": "JUMP_FORWARD", "arg": 3}, *RETURN_A], "label"),
        ([RESUME, {"op": "LOAD_FAST", "arg": "a"}, {"op": "RETURN_VALUE"}], "integer"),
        ([RESUME, {"op": "LOAD_FAST"}, {"op": "RETURN_VALUE"}], "LOAD_FAST"),
        ([RESUME, {"op": "LOAD_FAST", "arg": 5}, {"op": "RETURN_VALUE"}], "varnames"),
        ([RESUME, {"op": "LOAD_CONST", "arg": 2}, {"op": "RETURN_VALUE"}], "consts"),
        ([RESUME, {"op": "LOAD_GLOBAL", "arg": 3}, {"op": "RETURN_VALUE"}], "names"),
        ([RESUME, {"op": "LOAD_FAST", "arg": 0}, {"op": "RETURN_VALUE", "arg": 7}], "RETURN_VALUE"),
        ([RESUME, {"op": "POP_TOP"}, *RETURN_A], "stack"),
        ([RESUME, {"op": "LOAD_FAST", "arg": 0}, {"op": "TO_BOOL"}, {"op": "CACHE"}, {"op": "RETURN_VALUE"}], "CACHE"),
        ([RESUME, {"op": "LOAD_FAST", "arg": 0}, {"op": "BINARY_OP", "arg": 99}, {"op": "RETURN_VALUE"}], "BINARY_OP"),
    ],
    ids=[
        "unknown opname",
        "undefined label",
        "duplicate label",
        "jump without a label",
        "label where an integer belongs",
        "missing argument",
        "local index out of range",
        "constant index out of range",
        "name index out of range",
        "argument on an instruction without one",
        "stack underflow",
        "explicit CACHE",
        "invalid binary operation",
    ],
)
def test_invalid_program_is_rejected_with_a_message_naming_the_problem(instructions: list, message: str) -> None:
    with pytest.raises(AssemblerError, match=message):
        assemble_ab(*instructions)


def test_conditional_jump_to_an_earlier_label_is_rejected() -> None:
    instructions = [
        {**RESUME, "label": "top"},
        {"op": "LOAD_FAST", "arg": 0},
        {"op": "TO_BOOL"},
        {"op": "POP_JUMP_IF_FALSE", "arg": "top"},
        *RETURN_A,
    ]

    with pytest.raises(AssemblerError, match="POP_JUMP_IF_FALSE can only jump forward"):
        assemble_ab(*instructions)


def test_backward_jump_to_a_later_label_is_rejected() -> None:
    instructions = [
        RESUME,
        {"op": "JUMP_BACKWARD", "arg": "end"},
        {"op": "LOAD_FAST", "arg": 0, "label": "end"},
        {"op": "RETURN_VALUE"},
    ]

    with pytest.raises(AssemblerError, match="JUMP_BACKWARD can only jump backward"):
        assemble_ab(*instructions)


def test_more_parameters_than_local_variables_is_rejected() -> None:
    with pytest.raises(AssemblerError, match="varnames"):
        assemble(program(RESUME, *RETURN_A, varnames=("a",)), name="f", argcount=2)


def test_duplicate_variable_names_are_rejected() -> None:
    with pytest.raises(AssemblerError, match="varnames"):
        assemble(program(RESUME, *RETURN_A, varnames=("a", "a")), name="f", argcount=2)
