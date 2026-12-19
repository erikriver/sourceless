"""Instruction diff against compile() of the reference, and the per-path summary."""

from fakes import ADD, run_record

from sourceless.metrics import instruction_diff, reference_listing, summarize


def test_reference_listing_is_what_compile_produces_for_the_reference_function() -> None:
    assert reference_listing(ADD) == [
        ["RESUME", "0"],
        ["LOAD_FAST_BORROW_LOAD_FAST_BORROW", "a, b"],
        ["BINARY_OP", "+"],
        ["RETURN_VALUE", ""],
    ]


def test_identical_listing_has_similarity_one_and_an_empty_diff() -> None:
    reference = reference_listing(ADD)

    diff = instruction_diff(reference, reference)

    assert diff == {
        "reference_instructions": 4,
        "candidate_instructions": 4,
        "opcode_similarity": 1.0,
        "identical": True,
        "diff": [],
    }


def test_diff_lists_reference_only_and_candidate_only_instructions() -> None:
    reference = [["RESUME", "0"], ["LOAD_FAST_BORROW", "a"], ["RETURN_VALUE", ""]]
    candidate = [["RESUME", "0"], ["LOAD_FAST", "a"], ["NOP", ""], ["RETURN_VALUE", ""]]

    diff = instruction_diff(reference, candidate)

    assert diff["diff"] == ["-LOAD_FAST_BORROW a", "+LOAD_FAST a", "+NOP"]
    assert (diff["reference_instructions"], diff["candidate_instructions"]) == (3, 4)
    assert diff["identical"] is False
    assert diff["opcode_similarity"] == round(2 * 2 / 7, 3)


def test_other_variable_names_change_the_listing_but_not_the_opcode_similarity() -> None:
    reference = [["LOAD_FAST", "total"], ["RETURN_VALUE", ""]]
    candidate = [["LOAD_FAST", "acc"], ["RETURN_VALUE", ""]]

    diff = instruction_diff(reference, candidate)

    assert diff["opcode_similarity"] == 1.0
    assert diff["identical"] is False


def test_candidate_that_was_never_built_has_no_diff() -> None:
    assert instruction_diff(reference_listing(ADD), None) is None


def test_summary_counts_passes_failures_tokens_and_failed_attempts_per_path() -> None:
    runs = [
        run_record("add", "source", ["pass"], 1.0),
        run_record("gcd", "source", ["wrong_result", "pass"], 0.5),
        run_record("add", "raw", ["invalid_output", "interpreter_crash", "timeout", "interpreter_crash"], None),
    ]

    summary = summarize(runs)

    assert summary["source"] == {
        "tasks": 2,
        "passed_first_attempt": 1,
        "passed_after_retries": 1,
        "failed": 0,
        "input_tokens": 300,
        "output_tokens": 30,
        "thinking_tokens": 120,
        "mean_opcode_similarity": 0.75,
        "attempts": 3,
        "attempts_with_thinking": 3,
        "failed_attempts": {
            "invalid_output": 0,
            "assembler_error": 0,
            "interpreter_crash": 0,
            "wrong_result": 1,
            "timeout": 0,
        },
    }
    assert summary["raw"]["failed"] == 1
    assert summary["raw"]["mean_opcode_similarity"] is None
    assert summary["raw"]["failed_attempts"]["interpreter_crash"] == 2


def test_thinking_is_detected_from_tokens_even_when_no_thinking_block_is_returned() -> None:
    run = run_record("add", "source", ["pass"], 1.0)
    run["attempts"] = [{"outcome": "pass", "thinking_blocks": 0, "thinking_tokens": 12}]
    quiet = run_record("gcd", "source", ["pass"], 1.0)
    quiet["attempts"] = [{"outcome": "pass", "thinking_blocks": 0, "thinking_tokens": 0}]

    assert summarize([run, quiet])["source"]["attempts_with_thinking"] == 1
