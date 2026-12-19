# Results

- Model: `claude-opus-5-5`
- CPython 3.14.6 (bytecode magic `2b0e0d0a`), `bytecode` 0.19.3, `anthropic` SDK 2.23.0
- 10 tasks x 3 paths, at most 4 attempts per task and path (the first one plus retries that get the failure as feedback), 10 s per candidate
- Responses in which the model used extended thinking: source 0 of 10, assembly 5 of 10, raw 31 of 31
- results.json generated: 2026-12-19T15:44:19+00:00

Every number below is computed from `results/results.json`.

## Summary

| Path | Passed on 1st attempt | Passed after retries | Failed | Input tokens | Output tokens | of which thinking | Mean opcode similarity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| source | 10/10 | 0/10 | 0/10 | 2,625 | 558 | 0 | 0.90 |
| assembly | 10/10 | 0/10 | 0/10 | 36,005 | 7,006 | 1,930 | 0.71 |
| raw | 1/10 | 3/10 | 6/10 | 148,325 | 33,889 | 24,379 | 0.64 |

## Outcome per task

A passed task shows the attempt that passed. A failed task shows the failure of its last attempt.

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

## Failed attempts by category

| Path | Attempts | Invalid output | Assembler error | Interpreter crash | Wrong result | Timeout |
| --- | --- | --- | --- | --- | --- | --- |
| source | 10 | 0 | 0 | 0 | 0 | 0 |
| assembly | 10 | 0 | 0 | 0 | 0 | 0 |
| raw | 31 | 22 | 0 | 5 | 0 | 0 |

## Instruction diff against compile() of the reference solution

Similarity of the opcode sequences (0 to 1) between the last attempt and what `compile()` produces for
the reference solution. It measures distance from the compiler's output, not correctness. `n/a` means the
last attempt never became a code object. The full diffs are in `results/results.json`.

| Task | source | assembly | raw |
| --- | --- | --- | --- |
| poly | 1.00 (identical) | 0.77 | 0.75 |
| max_of_two | 1.00 | 0.63 | 0.56 |
| sign | 0.61 | 0.88 | 0.81 |
| clamp | 1.00 (identical) | 0.62 | n/a |
| is_leap_year | 0.54 | 0.65 | n/a |
| gcd | 0.88 | 0.44 | 0.39 |
| factorial | 1.00 (identical) | 0.83 | 0.68 |
| fibonacci | 0.92 | 0.63 | n/a |
| collatz_steps | 1.00 (identical) | 0.78 | n/a |
| is_prime | 1.00 | 0.81 | n/a |
