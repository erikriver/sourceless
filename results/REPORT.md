# Results

- Model: `claude-opus-5-5`
- CPython 3.14.6 (bytecode magic `2b0e0d0a`), `bytecode` 0.19.3, `anthropic` SDK 2.23.0
- 10 tasks x 1 paths, at most 4 attempts per task and path (the first one plus retries that get the failure as feedback), 10 s per candidate
- Responses in which the model used extended thinking: source 0 of 10
- Finished: 2026-12-19T15:15:40+00:00

Every number below is computed from `results/results.json`.

## Summary

| Path | Passed on 1st attempt | Passed after retries | Failed | Input tokens | Output tokens | Mean opcode similarity |
| --- | --- | --- | --- | --- | --- | --- |
| source | 10/10 | 0/10 | 0/10 | 2,625 | 558 | 0.90 |

## Outcome per task

A passed task shows the attempt that passed. A failed task shows the failure of its last attempt.

| Task | source |
| --- | --- |
| poly | pass (attempt 1) |
| max_of_two | pass (attempt 1) |
| sign | pass (attempt 1) |
| clamp | pass (attempt 1) |
| is_leap_year | pass (attempt 1) |
| gcd | pass (attempt 1) |
| factorial | pass (attempt 1) |
| fibonacci | pass (attempt 1) |
| collatz_steps | pass (attempt 1) |
| is_prime | pass (attempt 1) |

## Failed attempts by category

| Path | Attempts | Invalid output | Assembler error | Interpreter crash | Wrong result | Timeout |
| --- | --- | --- | --- | --- | --- | --- |
| source | 10 | 0 | 0 | 0 | 0 | 0 |

## Instruction diff against compile() of the reference solution

Similarity of the opcode sequences (0 to 1) between the last attempt and what `compile()` produces for
the reference solution. It measures distance from the compiler's output, not correctness. `n/a` means the
last attempt never became a code object. The full diffs are in `results/results.json`.

| Task | source |
| --- | --- |
| poly | 1.00 (identical) |
| max_of_two | 1.00 |
| sign | 0.61 |
| clamp | 1.00 (identical) |
| is_leap_year | 0.54 |
| gcd | 0.88 |
| factorial | 1.00 (identical) |
| fibonacci | 0.92 |
| collatz_steps | 1.00 (identical) |
| is_prime | 1.00 |
