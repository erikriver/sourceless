# sourceless

Can a language model emit CPython bytecode straight from a description in natural language, without writing
Python source code? This repository measures that on ten small functions. It is an experiment for a talk
proposal, and a negative result counts as a result.

## What is measured

Each task is a small pure function (arithmetic, conditionals, loops) given as a natural-language
specification, a signature and tests. The model is asked for it along three paths:

| Path | The model writes | What turns it into a code object |
| --- | --- | --- |
| A `source` | Python source | `compile()`. This is the baseline. |
| B `assembly` | JSON: instructions with opnames, real arguments and labels, plus its tables of constants, names and variables | An assembler (a thin layer over the [`bytecode`](https://pypi.org/project/bytecode/) library) that resolves jumps, inserts the inline `CACHE` entries and computes the stack size |
| C `raw` | JSON: all 18 fields of the code object, `co_code` as hexadecimal text | Nothing. `code.replace()` on a template, with exactly those values |

A candidate that fails goes back to the model together with the failure (the assembler's error, the crash,
the first failing test), up to three times. Every attempt is recorded.

CPython does not verify bytecode: a malformed code object can crash the interpreter or make it hang. So every
candidate is built, disassembled and called in a child process with a timeout and an empty environment. The
main process only exchanges JSON with it.

For each task and path, `results/results.json` records whether the task passed on the first attempt or after
retries, the failure category of each failed attempt, the input and output tokens, and a diff between the
candidate's instructions and what `compile()` produces for a reference solution.

## Run it

You need [uv](https://docs.astral.sh/uv/). The project pins CPython 3.14.6, because bytecode is specific to a
Python version: every opcode, cache size and code object field used here was checked against that one.

```
uv sync
uv run python demo/handmade.py   # a code object built by hand, disassembled and run
uv run pytest                    # assembler, runner and the rest; no model is called

export ANTHROPIC_API_KEY=...
export MODEL=...                 # the Anthropic model to test
uv run experiment                # writes results/results.json and results/raw/
uv run report                    # writes results/REPORT.md
```

Every request and raw response is saved in `results/raw/`, in a file named after a hash of the request.
`uv run experiment` answers a request it has seen before from disk. With the files in this repository and
`MODEL=claude-opus-5-5` it therefore reproduces `results.json` without calling the model, and needs no API
key. Delete `results/raw/` to ask the model again.

## Conditions

These choices shape the results.

- **Prompt.** The model sees the specification and the signature, never the tests or the reference solution.
  All paths get the same rules: a pure function that uses only arithmetic, comparisons, conditionals and
  loops, and calls no built-in other than `range`. Paths B and C are also told not to write Python source.
- **Bytecode reference.** The prompts of paths B and C contain a reference generated from the running
  interpreter: the instruction names (for C also the opcode numbers and the sizes of the inline caches), the
  arguments of `BINARY_OP` and `COMPARE_OP`, and notes on how the instructions these tasks need behave. It
  contains no worked example. The notes follow the Python 3.14 documentation of `dis`, except in two places
  where bytecode that only follows the documentation is wrong: the low bits of the `COMPARE_OP` argument
  (`tests/test_runner.py` shows what happens without them) and `FOR_ITER` skipping the `END_FOR` at its jump
  target (`Python/bytecodes.c` in CPython). So the experiment measures emitting bytecode with the manual at
  hand, not recalling the opcode table of CPython 3.14 from memory.
- **Attempts.** One conversation per task and path: a first attempt and at most three retries. The feedback
  is the failure category and its detail, for example the first failing call with the value it returned.
- **Model settings.** `max_tokens` is 16,000. No sampling parameters are sent, and neither is `thinking`, so
  the model's default applies.
- **Tests.** Between 7 and 13 calls per task. A result must have the expected value and the expected type.
- **Failure categories.**

| Category | Meaning |
| --- | --- |
| invalid output | The reply cannot be turned into a candidate: it is not in the requested format, the source does not compile or does not define the function, or (path C) CPython refuses to build a code object from the fields. |
| assembler error | Path B only: the assembler rejects the program. |
| interpreter crash | The child process died, or ended before it finished its tests. |
| wrong result | The candidate ran, and a call returned the wrong value or raised an exception. |
| timeout | The child process was stopped after 10 seconds. |

## Results

One run: model `claude-opus-5-5`, CPython 3.14.6, 19 December 2026. Every number below comes from
`results/results.json`. `results/REPORT.md` has the full tables.

| Path | Passed on 1st attempt | Passed after retries | Failed | Input tokens | Output tokens | of which thinking | Mean opcode similarity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| source | 10/10 | 0/10 | 0/10 | 2,625 | 558 | 0 | 0.90 |
| assembly | 10/10 | 0/10 | 0/10 | 36,005 | 7,006 | 1,930 | 0.71 |
| raw | 1/10 | 3/10 | 6/10 | 148,325 | 33,889 | 24,379 | 0.64 |

| Task | source | assembly | raw |
| --- | --- | --- | --- |
| poly | pass (attempt 1) | pass (attempt 1) | pass (attempt 2) |
| max_of_two | pass (attempt 1) | pass (attempt 1) | pass (attempt 1) |
| sign | pass (attempt 1) | pass (attempt 1) | pass (attempt 2) |
| clamp | pass (attempt 1) | pass (attempt 1) | **failed**: invalid output |
| is_leap_year | pass (attempt 1) | pass (attempt 1) | **failed**: invalid output |
| gcd | pass (attempt 1) | pass (attempt 1) | pass (attempt 2) |
| factorial | pass (attempt 1) | pass (attempt 1) | **failed**: interpreter crash |
| fibonacci | pass (attempt 1) | pass (attempt 1) | **failed**: invalid output |
| collatz_steps | pass (attempt 1) | pass (attempt 1) | **failed**: invalid output |
| is_prime | pass (attempt 1) | pass (attempt 1) | **failed**: invalid output |

What this run shows:

- **With an assembler, every task passed on the first attempt.** Path B matched the source baseline, 10 of 10,
  with no assembler error. None of its ten answers is the instruction sequence that `compile()` produces for
  the reference solution; the mean opcode similarity is 0.71.
- **Without one, 4 of 10 tasks passed, and only 1 on the first attempt.** The four are `max_of_two`, `gcd`,
  `poly` and `sign`, whose reference solutions compile to 9, 12, 13 and 17 instructions. `clamp`, with 15,
  failed, and so did the five tasks with 19 to 33.
- **Raw answers failed before they could be wrong.** Of the 31 raw attempts, 4 passed, 22 were invalid output
  and 5 crashed the interpreter. None ran to the end with a wrong value, and none timed out. The `detail` of
  each attempt says why:
  - 9 times CPython refused the code object with `co_code is malformed`;
  - 7 times `co_code` was not a valid hexadecimal string: 5 with an odd number of digits, 2 with a character
    that is not a hexadecimal digit;
  - 6 times the reply was not valid JSON;
  - 4 times the interpreter aborted with `Fatal Python error: ... Executing a cache`;
  - once the child process ended with exit code 0 before it finished its first test.
- **The model reasoned before most bytecode answers.** `results.json` records thinking tokens in none of the
  source attempts, in 5 of the 10 assembly attempts and in all 31 raw attempts, where they are 24,379 of the
  33,889 output tokens.

## What the results do not show

- **Whether the model avoided Python source.** The prompts forbid it in the reply. What the model did in its
  reasoning, for instance whether it drafted source there and translated it, cannot be seen in this data.
- **What happens without the bytecode reference.** That condition was not run.
- **Anything beyond one model, one run and ten small tasks.** Each task and path ran once, and the model's
  answers are not deterministic, so single outcomes can change from run to run.
- **A pure comparison of B and C.** The assembler of path B does two things besides its bookkeeping: it
  rejects a program whose stack would underflow, and the library under it re-encodes `COMPARE_OP`, which
  supplies the low bits of that argument. Path C gets neither.
- **How a more forgiving path C would fare.** Its format is strict JSON with a hexadecimal string that
  `bytes.fromhex` accepts. A reply that breaks that string in the wrong place is an invalid output; it is
  not repaired.
- **Correctness beyond the tests.** Passing tests do not prove that bytecode is valid in every respect. The
  opcode similarity measures distance from the compiler's output, not correctness.

## Layout

```
demo/handmade.py           a code object built by hand, commented unit by unit
tasks/*.toml               the ten tasks: specification, signature, tests, reference solution
src/sourceless/
  experiment.py report.py  the two commands
  agent.py                 the attempt loop
  prompts.py               everything the model is told
  llm.py                   Anthropic client that stores every exchange
  candidates.py            reply -> candidate; text handling only
  runner.py worker.py      parent and child side of the isolated execution
  assembler.py             path B
  rawcode.py               path C
  listing.py metrics.py    instruction listings, diffs and totals
tests/                     pytest; no model is called
results/                   results.json, REPORT.md and the raw responses of the run above
```
