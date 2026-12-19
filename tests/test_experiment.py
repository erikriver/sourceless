"""The whole pipeline with a scripted model: task -> prompt -> candidate -> worker -> metrics -> results."""

import json
import platform
from typing import Any

import pytest
from fakes import ADD, BAD, GOOD, ScriptedModel

from sourceless.experiment import main, run_experiment


def test_experiment_runs_every_task_on_every_path_and_summarizes() -> None:
    results = run_experiment("fake-model", [ADD], ScriptedModel(BAD, GOOD), paths=("source",))

    assert [(run["task"], run["path"], run["attempts_used"]) for run in results["runs"]] == [("add", "source", 2)]
    assert results["summary"]["source"]["passed_after_retries"] == 1
    assert results["summary"]["source"]["failed_attempts"]["wrong_result"] == 1


def test_results_record_the_conditions_of_the_run() -> None:
    meta = run_experiment("fake-model", [ADD], ScriptedModel(GOOD), paths=("source",))["meta"]

    assert meta["model"] == "fake-model"
    assert meta["python"] == platform.python_version()
    assert (meta["tasks"], meta["paths"], meta["max_attempts"]) == (1, ["source"], 4)


def test_results_are_plain_json() -> None:
    results = run_experiment("fake-model", [ADD], ScriptedModel(GOOD), paths=("source",))

    assert json.loads(json.dumps(results)) == results


def test_main_refuses_to_run_without_a_model(monkeypatch: Any) -> None:
    monkeypatch.delenv("MODEL", raising=False)

    with pytest.raises(SystemExit, match="MODEL"):
        main()
