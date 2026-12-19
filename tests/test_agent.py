"""The attempt loop, driven by a scripted fake model. Candidates still run in real worker processes."""

from typing import Any

from fakes import ADD, BAD, GOOD, ScriptedModel

from sourceless.agent import MAX_ATTEMPTS, solve
from sourceless.metrics import reference_listing


def run(model: ScriptedModel) -> dict[str, Any]:
    return solve(ADD, "source", model, reference_listing(ADD))


def test_pass_on_the_first_attempt_stops_there() -> None:
    model = ScriptedModel(GOOD)

    record = run(model)

    assert (record["task"], record["path"]) == ("add", "source")
    assert record["passed"] and record["passed_first_attempt"] and not record["passed_after_retries"]
    assert record["failure_category"] is None
    assert record["attempts_used"] == 1 and len(model.calls) == 1
    assert record["attempts"][0]["outcome"] == "pass"
    assert record["attempts"][0]["raw_response"] == "raw/add/source/attempt-1.json"
    assert (record["attempts"][0]["thinking_blocks"], record["attempts"][0]["thinking_tokens"]) == (0, 0)


def test_failure_is_fed_back_to_the_model_and_a_retry_can_pass() -> None:
    model = ScriptedModel(BAD, GOOD)

    record = run(model)

    assert record["passed"] and record["passed_after_retries"] and not record["passed_first_attempt"]
    assert record["attempts_used"] == 2
    assert [attempt["outcome"] for attempt in record["attempts"]] == ["wrong_result", "pass"]
    retry = model.calls[1]["messages"]
    assert [message["role"] for message in retry] == ["user", "assistant", "user"]
    assert retry[1]["content"] == BAD
    assert "wrong result" in retry[2]["content"]
    assert "add(1, 2) returned 4, expected 3" in retry[2]["content"]


def test_gives_up_after_the_first_attempt_plus_three_retries() -> None:
    model = ScriptedModel(BAD)

    record = run(model)

    assert MAX_ATTEMPTS == 4
    assert len(model.calls) == 4 and record["attempts_used"] == 4
    assert not record["passed"] and not record["passed_first_attempt"] and not record["passed_after_retries"]
    assert record["failure_category"] == "wrong_result"


def test_tokens_are_summed_over_all_attempts() -> None:
    record = run(ScriptedModel(BAD, BAD, GOOD))

    assert (record["input_tokens"], record["output_tokens"], record["thinking_tokens"]) == (300, 30, 0)


def test_reply_that_cannot_be_parsed_is_invalid_output() -> None:
    model = ScriptedModel("", GOOD)

    record = run(model)

    assert [attempt["outcome"] for attempt in record["attempts"]] == ["invalid_output", "pass"]
    assert "invalid output" in model.calls[1]["messages"][2]["content"]


def test_reply_cut_off_by_the_token_limit_is_invalid_output() -> None:
    record = run(ScriptedModel(GOOD, stop_reason="max_tokens"))

    assert not record["passed"]
    assert record["failure_category"] == "invalid_output"
    assert "max_tokens" in record["attempts"][0]["detail"]


def test_each_attempt_records_its_instruction_diff_against_the_reference() -> None:
    record = run(ScriptedModel(BAD, GOOD))

    assert record["attempts"][0]["instruction_diff"]["identical"] is False
    assert record["attempts"][1]["instruction_diff"]["identical"] is True
    assert record["instruction_diff"] == record["attempts"][1]["instruction_diff"]


def test_task_prompt_shows_the_spec_and_signature_but_not_the_tests_or_reference() -> None:
    model = ScriptedModel(GOOD)

    run(model)

    prompt = model.calls[0]["messages"][0]["content"]
    assert ADD.spec in prompt and ADD.signature in prompt
    assert "expected" not in prompt and "return a + b" not in prompt
