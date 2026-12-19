"""A CPython 3.14 code object built by hand, one code unit at a time.

Run it:

    uv run python demo/handmade.py

There is no Python source for the function below, only numbers. It is Euclid's algorithm:

    def gcd(a, b):
        while b:
            a, b = b, a % b
        return a

Bytecode belongs to one CPython version. Every opcode, cache size and field used here was checked against
the Python 3.14 documentation of `dis` and `types.CodeType`. Other versions reject it or, worse, misread it.
"""

import dis
import sys
import types

assert sys.version_info[:2] == (3, 14), "this bytecode is for CPython 3.14 only"

op = dis.opmap  # opcode name -> number in *this* interpreter; the numbers are reshuffled between releases

# Some instructions own "inline cache entries": zeroed code units right after them, where the specializing
# interpreter keeps its notes. They have to be there, and jump distances have to count them.
CACHE = (op["CACHE"], 0)

# One instruction = one code unit = two bytes: (opcode, argument).
# The parameters live in numbered local slots: slot 0 is a, slot 1 is b.
# The compiler would use LOAD_FAST_BORROW and fused pairs such as LOAD_FAST_LOAD_FAST here. The plain
# instructions below are just as valid and easier to read.
CODE_UNITS = [
    # byte 0
    (op["RESUME"], 0),  # every function starts with RESUME; 0 = "at the start of a function"
    # byte 2: top of the loop, `while b:`
    (op["LOAD_FAST"], 1),  # push b                                    stack: b
    (op["TO_BOOL"], 0),  # replace it by bool(b); since 3.13 a conditional jump wants a real bool
    CACHE,  # TO_BOOL owns 3 cache entries
    CACHE,
    CACHE,
    (op["POP_JUMP_IF_FALSE"], 13),  # pop it; if False skip 13 code units, counted after its cache -> byte 42
    CACHE,  # POP_JUMP_IF_FALSE owns 1 cache entry
    # byte 16: loop body, `a, b = b, a % b`
    (op["LOAD_FAST"], 1),  # push b                                    stack: b
    (op["LOAD_FAST"], 0),  # push a                                    stack: b, a
    (op["LOAD_FAST"], 1),  # push b                                    stack: b, a, b
    (op["BINARY_OP"], 6),  # 6 means %: pop two, push a % b            stack: b, a % b
    CACHE,  # BINARY_OP owns 5 cache entries
    CACHE,
    CACHE,
    CACHE,
    CACHE,
    (op["STORE_FAST"], 1),  # pop into b                               stack: b (the old one)
    (op["STORE_FAST"], 0),  # pop into a                               stack: empty
    (op["JUMP_BACKWARD"], 20),  # go back 20 code units, counted after its cache -> byte 2
    CACHE,  # JUMP_BACKWARD owns 1 cache entry
    # byte 42: after the loop, `return a`
    (op["LOAD_FAST"], 0),  # push a                                    stack: a
    (op["RETURN_VALUE"], 0),  # return the top of the stack
]

# Location table: the source line of each code unit, for tracebacks. There is no source, so every unit
# claims line 1. An entry covers up to 8 code units and takes two bytes here:
# 0x80 | (13 << 3) | (units - 1), where 13 is the entry kind "line only, no columns", then a line delta of 0.
LINETABLE = bytes([0xEF, 0, 0xEF, 0, 0xEE, 0])  # 8 + 8 + 7 = 23 code units

code = types.CodeType(
    2,  # co_argcount: two positional parameters
    0,  # co_posonlyargcount: none of them is positional-only
    0,  # co_kwonlyargcount: no keyword-only parameters
    2,  # co_nlocals: two local slots
    3,  # co_stacksize: the deepest the stack gets is [b, a, b]
    3,  # co_flags: CO_OPTIMIZED | CO_NEWLOCALS, what every plain function has
    bytes(byte for unit in CODE_UNITS for byte in unit),  # co_code: 23 code units, 46 bytes
    (),  # co_consts: no constants
    (),  # co_names: no globals, no attributes
    ("a", "b"),  # co_varnames: the names of the local slots
    "<handmade>",  # co_filename
    "gcd",  # co_name
    "gcd",  # co_qualname
    1,  # co_firstlineno
    LINETABLE,  # co_linetable
    b"",  # co_exceptiontable: no try blocks
)

gcd = types.FunctionType(code, {})  # a function is a code object plus the globals it runs in

if __name__ == "__main__":
    print("co_code =", code.co_code.hex())
    print()
    dis.dis(code, show_caches=True, show_offsets=True)
    print()
    for a, b in [(48, 18), (1071, 462), (17, 5), (0, 9)]:
        print(f"gcd({a}, {b}) = {gcd(a, b)}")
    assert (gcd(48, 18), gcd(1071, 462), gcd(17, 5), gcd(0, 9)) == (6, 21, 1, 9)
