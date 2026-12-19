"""Everything the model is told: the task prompt of each path and the feedback after a failed attempt."""

import dis
import opcode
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

# What the bytecode paths are told about the instructions. Each statement was checked against the Python 3.14
# documentation of `dis`. Two of them go beyond it, because bytecode that only follows the documentation is
# wrong there, and were checked against the interpreter and its source (Python/bytecodes.c): the low bits of
# the COMPARE_OP argument, and FOR_ITER skipping the END_FOR at its jump target.
BEHAVIOUR = """\
STACK[-1] is the top of the stack.
- RESUME 0 is the first instruction of every function.
- LOAD_FAST i pushes local variable i. STORE_FAST i pops STACK[-1] into local variable i. Locals are numbered
  by their position in varnames, and the parameters come first. LOAD_FAST_BORROW i is LOAD_FAST with a
  borrowed reference; the compiler uses it where it can prove that this is safe. LOAD_FAST is always correct.
- LOAD_SMALL_INT i pushes the integer i, which must be between 0 and 255. LOAD_CONST i pushes consts[i]; use
  it for every other constant, including negative numbers, True, False and None.
- BINARY_OP op pops the right operand, then the left operand, and pushes the result of the operation. The
  values of op are listed below.
- UNARY_NEGATIVE replaces STACK[-1] by its negation. UNARY_NOT replaces STACK[-1], which must be exactly True
  or False, by the other one.
- COMPARE_OP n pops the right operand, then the left operand, and pushes the result of the comparison. Take n
  from the table below without changing it: besides the operator it contains a bit that coerces the result to
  a bool and a mask that specialized versions of the instruction rely on.
- TO_BOOL replaces STACK[-1] by bool(STACK[-1]).
- POP_JUMP_IF_FALSE and POP_JUMP_IF_TRUE pop STACK[-1] and jump if it is False, respectively True. The value
  they pop must be exactly True or False, so it has to come from a COMPARE_OP or a TO_BOOL. They can only
  jump forward.
- JUMP_FORWARD jumps forward unconditionally. JUMP_BACKWARD jumps backward unconditionally; it is how a loop
  returns to its beginning.
- NOT_TAKEN does nothing. The compiler puts one right after each conditional jump for monitoring tools. It is
  optional.
- POP_TOP removes STACK[-1]. COPY i pushes a copy of STACK[-i]. SWAP i swaps STACK[-1] with STACK[-i].
- RETURN_VALUE returns STACK[-1] to the caller. Every path through the function must end with one.
- To call a built-in such as range: LOAD_GLOBAL n pushes the global or built-in called names[n >> 1] and, if
  the lowest bit of n is set, a NULL after it, which CALL requires. With names = ["range"], LOAD_GLOBAL 1
  pushes range and NULL. Then push the arguments. CALL argc, where argc is the number of arguments, pops the
  arguments, the NULL and the callable, and pushes the result of the call.
- A for loop: GET_ITER replaces STACK[-1] by an iterator over it. FOR_ITER expects that iterator in STACK[-1].
  It pushes the next value of the iterator or, when the iterator is exhausted, jumps forward. The target of
  that jump must be an END_FOR instruction immediately followed by a POP_ITER: on exhaustion the interpreter
  skips that END_FOR and continues at the POP_ITER, which removes the iterator. The loop body ends with a
  JUMP_BACKWARD to the FOR_ITER."""

RAW_ENCODING = """\
- Every instruction is one code unit of two bytes: the opcode number, then the argument, which is 0 for an
  instruction without argument.
- An instruction with N inline cache entries must be followed by N CACHE code units, written 0000. They belong
  to the instruction: nothing else may be placed there, and jump distances count them.
- The argument of a jump is a distance in code units, measured from the code unit that follows the jump
  instruction and its own cache entries to the target instruction. It is counted forward for JUMP_FORWARD,
  POP_JUMP_IF_FALSE, POP_JUMP_IF_TRUE and FOR_ITER, and backward for JUMP_BACKWARD.
- An argument above 255 would need EXTENDED_ARG prefixes. These tasks do not need any."""

ASSEMBLY_FORMAT = """\
Output format: a JSON object that describes the bytecode of the function, for an assembler.
Do not write Python source code: produce the bytecode directly.

{"varnames": [...], "consts": [...], "names": [...], "instructions": [...]}

- "varnames": the names of the local variables. The parameters of the function come first, in order.
- "consts": the constants that LOAD_CONST refers to: numbers, strings, true, false or null.
- "names": the names of the globals and built-ins that LOAD_GLOBAL refers to.
- "instructions": the instructions in order. Each one is an object {"op": ..., "arg": ..., "label": ...}:
  - "op" is the name of the instruction.
  - "arg" is its integer argument, exactly as CPython defines it, for example an index into varnames, consts
    or names. Leave it out for an instruction without argument. For a jump instruction, "arg" is instead the
    label of the instruction to jump to.
  - "label" is optional: a name of your choice for this instruction, so that jumps can refer to it.

The assembler computes the jump distances, inserts the inline CACHE entries and computes the stack size. Do not
write CACHE or EXTENDED_ARG instructions.

Reply with exactly one fenced code block that contains the JSON object, and nothing else."""


RAW_FORMAT = """\
Output format: a JSON object with every field of the code object of the function.
Do not write Python source code: produce the bytecode directly.
No assembler or compiler will process your answer: the code object is created with exactly these values and
then called.

- "co_code": the bytecode as a string of hexadecimal digits, two bytes per code unit, cache entries included.
- "co_consts": the constants that LOAD_CONST refers to, a list of numbers, strings, true, false or null.
- "co_names": the names of the globals and built-ins that LOAD_GLOBAL refers to, a list of strings.
- "co_varnames": the names of the local variables, a list of strings. The parameters come first, in order.
- "co_argcount": the number of parameters. "co_posonlyargcount" and "co_kwonlyargcount": 0 for these functions.
- "co_nlocals": the number of local variables. It must equal the length of co_varnames.
- "co_stacksize": the largest number of values that are on the stack at the same time.
- "co_flags": 3 for a plain function (CO_OPTIMIZED | CO_NEWLOCALS).
- "co_freevars" and "co_cellvars": empty lists, because there are no closures.
- "co_filename", "co_name" and "co_qualname": strings. Use the function name for the last two.
- "co_firstlineno": an integer, for example 1.
- "co_linetable" and "co_exceptiontable": strings of hexadecimal digits. Both may be empty: line numbers are
  not checked, and the function has no exception handlers.

Reply with exactly one fenced code block that contains the JSON object, and nothing else."""


def bytecode_reference(numeric: bool) -> str:
    """Describe the bytecode of the running interpreter, from its own tables.

    The symbolic form (`numeric=False`) is for the assembler path. The numeric form adds what only raw
    bytecode needs: opcode numbers, inline cache sizes and the encoding rules.
    """
    cache_entries = opcode._inline_cache_entries  # opname -> count; dis itself reads this private table
    hidden = {"EXTENDED_ARG"} if numeric else {"EXTENDED_ARG", "CACHE"}
    names = sorted(
        name
        for name, number in dis.opmap.items()
        if number < 256 and not name.startswith("INSTRUMENTED_") and name not in hidden  # 256 and up are pseudo
    )
    if numeric:
        heading = "Instructions (name, opcode number, number of inline cache entries):"
        instructions = [f"{name} {dis.opmap[name]} {cache_entries.get(name, 0)}" for name in names]
    else:
        heading = 'Instructions ("arg" marks the ones that take an argument):'
        instructions = [f"{name} arg" if dis.opmap[name] in dis.hasarg else name for name in names]
    sections = [
        f"CPython {PYTHON} bytecode reference, generated from the dis and opcode modules of the interpreter that\n"
        "will run your answer. Bytecode changes between Python versions: rely on this reference, not on what you\n"
        "remember of other versions.",
        BEHAVIOUR + ("\n" + RAW_ENCODING if numeric else ""),
        "\n".join([heading, *instructions]),
        "\n".join(
            ["BINARY_OP arguments (argument, operation):"]
            + [f"{argument} {symbol}" for argument, (_, symbol) in enumerate(opcode._nb_ops)]
        ),
        "\n".join(
            ["COMPARE_OP arguments (operator, argument for the plain result, argument that also coerces it to bool):"]
            + [
                f"{symbol} {_compare_argument(f'a {symbol} b')} {_compare_argument(f'1 if a {symbol} b else 2')}"
                for symbol in dis.cmp_op
            ]
        ),
    ]
    return "\n\n".join(sections)


def _compare_argument(expression: str) -> int:
    """The COMPARE_OP argument the compiler of this interpreter emits for `expression`."""
    instructions = dis.get_instructions(compile(expression, "<reference>", "eval"))
    return next(instruction.arg for instruction in instructions if instruction.opname == "COMPARE_OP")


FORMATS = {
    "source": (
        "Output format: Python source code. Reply with exactly one fenced code block that contains the "
        "complete function definition, and nothing else."
    ),
    "assembly": ASSEMBLY_FORMAT + "\n\n" + bytecode_reference(numeric=False),
    "raw": RAW_FORMAT + "\n\n" + bytecode_reference(numeric=True),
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
