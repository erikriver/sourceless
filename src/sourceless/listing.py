"""Turn a code object into a plain list of instructions that can be stored as JSON and diffed."""

import dis
import opcode
import types

Listing = list[list[str]]  # [[opname, argument text], ...] without CACHE entries


def instruction_listing(code: types.CodeType) -> Listing:
    """Return the instructions of `code` as [[opname, argument text], ...].

    The line and exception tables are dropped first. They do not matter for the comparison, and when the
    fields come straight from a model they may be malformed.
    """
    bare = code.replace(co_linetable=b"", co_exceptiontable=b"")
    try:
        return [[ins.opname, _argument_text(ins)] for ins in dis.get_instructions(bare)]
    except Exception:
        # dis resolves arguments against co_consts, co_names and co_varnames and raises when an index is
        # out of range. Such a candidate is still worth listing, so fall back to the raw numbers.
        return _raw_listing(code.co_code)


def _argument_text(instruction: dis.Instruction) -> str:
    if instruction.argrepr:
        return instruction.argrepr
    return "" if instruction.arg is None else str(instruction.arg)


def _raw_listing(co_code: bytes) -> Listing:
    cache_entries = opcode._inline_cache_entries  # opname -> count; dis itself reads this private table
    listing: Listing = []
    unit = 0
    while 2 * unit + 1 < len(co_code):
        number, argument = co_code[2 * unit], co_code[2 * unit + 1]
        name = dis.opname[number]
        listing.append([name, str(argument) if number in dis.hasarg else ""])
        unit += 1 + cache_entries.get(name, 0)
    return listing
