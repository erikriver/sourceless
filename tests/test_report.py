"""The report is rendered from results.json alone."""

from fakes import run_record

from sourceless.metrics import summarize
from sourceless.report import render

RUNS = [
    run_record("add", "source", ["pass"], 1.0),
    run_record("add", "raw", ["invalid_output", "interpreter_crash", "timeout", "interpreter_crash"], None),
    run_record("gcd", "source", ["wrong_result", "pass"], 0.5),
    run_record("gcd", "raw", ["wrong_result", "wrong_result", "pass"], 0.8),
]
RESULTS = {
    "meta": {
        "model": "fake-model",
        "python": "3.14.6",
        "bytecode_magic": "2b0e0d0a",
        "bytecode_library": "0.19.3",
        "anthropic_sdk": "2.23.0",
        "tasks": 2,
        "paths": ["source", "raw"],
        "max_attempts": 4,
        "timeout_seconds": 10.0,
        "max_tokens": 16000,
        "generated_at": "2026-12-19T12:00:00+00:00",
    },
    "summary": summarize(RUNS),
    "runs": RUNS,
}


def test_report_names_the_model_and_interpreter() -> None:
    report = render(RESULTS)

    assert "`fake-model`" in report
    assert "CPython 3.14.6" in report
    assert "results.json generated: 2026-12-19T12:00:00+00:00" in report


def test_summary_table_has_one_row_per_path() -> None:
    report = render(RESULTS)

    assert "| source | 1/2 | 1/2 | 0/2 | 300 | 30 | 120 | 0.75 |" in report
    assert "| raw | 0/2 | 1/2 | 1/2 | 700 | 70 | 280 | 0.80 |" in report


def test_task_table_shows_the_passing_attempt_or_the_last_failure() -> None:
    report = render(RESULTS)

    assert "| add | pass (attempt 1) | **failed**: interpreter crash |" in report
    assert "| gcd | pass (attempt 2) | pass (attempt 3) |" in report


def test_failed_attempts_are_counted_by_category() -> None:
    report = render(RESULTS)

    assert "| source | 3 | 0 | 0 | 0 | 1 | 0 |" in report
    assert "| raw | 7 | 1 | 0 | 2 | 2 | 1 |" in report


def test_similarity_table_marks_identical_and_missing_listings() -> None:
    report = render(RESULTS)

    assert "| add | 1.00 (identical) | n/a |" in report
    assert "| gcd | 0.50 | 0.80 |" in report
