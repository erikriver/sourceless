"""The task files are data the whole experiment rests on, so they are checked too."""

from pathlib import Path

import pytest

from sourceless.runner import run_candidate
from sourceless.tasks import Task, load_tasks

TASKS_DIR = Path(__file__).resolve().parents[1] / "tasks"
TASKS = load_tasks(TASKS_DIR)

VALID = """
name = "double"
signature = "def double(x: int) -> int"
spec = "Return twice x."
reference = '''
def double(x: int) -> int:
    return x + x
'''
tests = [ { args = [2], expected = 4 } ]
"""


def test_there_are_ten_tasks_with_unique_names() -> None:
    assert len(TASKS) == 10
    assert len({task.name for task in TASKS}) == 10


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.name)
def test_reference_solution_passes_its_own_tests(task: Task) -> None:
    result = run_candidate("source", task.reference, name=task.name, argcount=task.argcount, tests=task.tests)

    assert result.outcome == "pass", result.detail


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.name)
def test_every_task_calls_the_function_enough_to_reach_specialized_bytecode(task: Task) -> None:
    # CPython specializes an instruction after it has run a couple of times, and some invalid bytecode only
    # misbehaves once that happens. One call per task would let it through.
    assert len(task.tests) >= 5


def test_argcount_is_read_from_the_signature() -> None:
    by_name = {task.name: task for task in TASKS}

    assert by_name["clamp"].argcount == 3
    assert by_name["poly"].argcount == 1


def test_valid_task_file_loads(tmp_path: Path) -> None:
    (tmp_path / "01_double.toml").write_text(VALID)

    (task,) = load_tasks(tmp_path)

    assert (task.name, task.argcount, task.spec) == ("double", 1, "Return twice x.")
    assert task.tests == ({"args": [2], "expected": 4},)


def test_test_case_with_the_wrong_number_of_arguments_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "01_double.toml").write_text(VALID.replace("args = [2]", "args = [2, 3]"))

    with pytest.raises(ValueError, match="01_double.toml"):
        load_tasks(tmp_path)


def test_signature_must_define_the_function_the_task_is_named_after(tmp_path: Path) -> None:
    (tmp_path / "01_double.toml").write_text(VALID.replace('name = "double"', 'name = "twice"'))

    with pytest.raises(ValueError, match="01_double.toml"):
        load_tasks(tmp_path)
