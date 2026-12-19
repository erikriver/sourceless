"""Path B's assembler: symbolic instructions in, code object out.

The model writes the instructions with their real arguments (indices into its own `varnames`, `consts` and
`names` tables, flag bits included) and names labels instead of computing jump distances. The assembler does
the bookkeeping: jump offsets, inline CACHE entries, the stack size and the code object itself. For that it
relies on the `bytecode` library, which supports CPython 3.14.

Two side effects of the library matter when reading the results:

- it rebuilds the tables from the instructions, so unused entries disappear and the order can change;
- it re-encodes COMPARE_OP, which fills in the mask bits that the specialized variants of that instruction
  depend on. A raw candidate (path C) gets no such help.
"""

import dis
import types
from collections.abc import Mapping, Sequence
from typing import Any

from bytecode import Bytecode, Compare, CompilerFlags, Instr, Label
from bytecode.instr import BITFLAG_OPCODES, DUAL_ARG_OPCODES

BACKWARD_JUMPS = frozenset({"JUMP_BACKWARD", "JUMP_BACKWARD_NO_INTERRUPT", "END_ASYNC_FOR"})  # all others go forward
ADDED_BY_THE_ASSEMBLER = frozenset({"CACHE", "EXTENDED_ARG"})


class AssemblerError(Exception):
    """The program cannot be assembled."""


def assemble(program: Mapping[str, Any], *, name: str, argcount: int) -> types.CodeType:
    """Build the code object of a function called `name` whose first `argcount` locals are its parameters.

    `program` has the keys `varnames`, `consts`, `names` and `instructions`. Each instruction is a mapping
    with `op` (the opname), optionally `arg` (an integer, or a label name for jumps) and optionally `label`
    (a name for this instruction, so that jumps can target it).
    """
    varnames, instructions = program["varnames"], program["instructions"]
    if len(set(varnames)) != len(varnames):
        raise AssemblerError("varnames lists the same name twice")
    if argcount > len(varnames):
        raise AssemblerError(f"varnames must start with the {argcount} parameter(s) but has {len(varnames)} entries")

    positions: dict[str, int] = {}
    for index, instruction in enumerate(instructions):
        label = instruction.get("label")
        if label is not None:
            if label in positions:
                raise AssemblerError(f"label {label!r} is defined twice")
            positions[label] = index
    labels = {label: Label() for label in positions}

    items: list[Instr | Label] = []
    for index, instruction in enumerate(instructions):
        if instruction.get("label") is not None:
            items.append(labels[instruction["label"]])
        where = f"instruction {index} ({instruction['op']})"
        try:
            items.append(_instruction(index, instruction, program, positions, labels))
        except AssemblerError as error:
            raise AssemblerError(f"{where}: {error}") from error
        except Exception as error:  # the library rejected the instruction
            raise AssemblerError(f"{where}: {error}") from error

    code = Bytecode(items)
    code.name = name
    code.filename = "<assembly>"
    code.argcount = argcount
    code.argnames = list(varnames[:argcount])
    code.flags = CompilerFlags.OPTIMIZED | CompilerFlags.NEWLOCALS
    try:
        return code.to_code()  # resolves jumps, inserts CACHE entries, computes the stack size
    except Exception as error:
        raise AssemblerError(f"{type(error).__name__}: {error}") from error


def _instruction(
    index: int,
    instruction: Mapping[str, Any],
    program: Mapping[str, Any],
    positions: Mapping[str, int],
    labels: Mapping[str, Label],
) -> Instr:
    opname, arg = instruction["op"], instruction.get("arg")
    opcode = dis.opmap.get(opname)
    if opcode is None or opcode >= 256 or opname.startswith("INSTRUMENTED_"):  # 256 and up are pseudo-instructions
        raise AssemblerError("unknown opname")
    if opname in ADDED_BY_THE_ASSEMBLER:
        raise AssemblerError(f"do not write {opname} instructions, the assembler adds them")

    if opcode in dis.hasjump:
        if not isinstance(arg, str):
            raise AssemblerError("the arg of a jump must be a label name")
        if arg not in positions:
            raise AssemblerError(f"jump to undefined label {arg!r}")
        target_is_later = positions[arg] > index
        if opname in BACKWARD_JUMPS and target_is_later:
            raise AssemblerError(f"{opname} can only jump backward, but label {arg!r} is defined later")
        if opname not in BACKWARD_JUMPS and not target_is_later:
            raise AssemblerError(f"{opname} can only jump forward, but label {arg!r} is not defined later")
        return Instr(opname, labels[arg])

    if isinstance(arg, str):
        raise AssemblerError("arg must be an integer; only jumps take a label name")
    if opcode not in dis.hasarg:
        if arg not in (None, 0):
            raise AssemblerError(f"{opname} takes no argument")
        return Instr(opname)
    if not isinstance(arg, int) or isinstance(arg, bool) or arg < 0:
        raise AssemblerError(f"{opname} needs a non-negative integer arg")
    return Instr(opname, _symbolic(opcode, arg, program))


def _symbolic(opcode: int, arg: int, program: Mapping[str, Any]) -> Any:
    """Translate a real oparg into the symbolic form the bytecode library works with."""
    if opcode in dis.haslocal:
        if opcode in DUAL_ARG_OPCODES:  # two 4-bit local indices in one argument
            return (_entry(program, "varnames", arg >> 4), _entry(program, "varnames", arg & 15))
        return _entry(program, "varnames", arg)
    if opcode in dis.hasname:
        if opcode in BITFLAG_OPCODES:  # the low bit is a flag, the rest is the index
            return (bool(arg & 1), _entry(program, "names", arg >> 1))
        return _entry(program, "names", arg)
    if opcode in dis.hasconst:
        return _entry(program, "consts", arg)
    if opcode in dis.hascompare:  # operator in the bits above the fifth, "coerce to bool" in the fifth
        return Compare((arg >> 5) + (arg & 16))
    return arg


def _entry(program: Mapping[str, Any], table: str, index: int) -> Any:
    entries: Sequence[Any] = program[table]
    if index >= len(entries):
        raise AssemblerError(f"index {index} is out of range for {table}, which has {len(entries)} entries")
    return entries[index]
