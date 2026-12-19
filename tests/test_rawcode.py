"""Path C: a code object built from fields given one by one. Nothing built here is executed."""

import json
import warnings
from pathlib import Path

import pytest
from fakes import ADD, as_raw_fields, compiled

from sourceless.rawcode import RAW_FIELDS, build_raw
from sourceless.tasks import Task, load_tasks

TASKS = load_tasks(Path(__file__).resolve().parents[1] / "tasks")


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.name)
def test_fields_of_compiler_output_rebuild_an_equal_code_object(task: Task) -> None:
    reference = compiled(task)
    as_sent_by_a_model = json.loads(json.dumps(as_raw_fields(reference)))

    rebuilt = build_raw(as_sent_by_a_model)

    assert rebuilt == reference
    assert (rebuilt.co_code, rebuilt.co_stacksize, rebuilt.co_filename) == (
        reference.co_code,
        reference.co_stacksize,
        reference.co_filename,
    )


def test_every_field_comes_from_the_candidate_and_none_from_the_template() -> None:
    fields = as_raw_fields(compiled(ADD)) | {
        "co_name": "other",
        "co_qualname": "Other.other",
        "co_filename": "<raw>",
        "co_firstlineno": 7,
        "co_stacksize": 9,
        "co_linetable": "",
        "co_consts": [None, 5, True],
    }

    code = build_raw(fields)

    assert (code.co_name, code.co_qualname, code.co_filename) == ("other", "Other.other", "<raw>")
    assert (code.co_firstlineno, code.co_stacksize, code.co_linetable) == (7, 9, b"")
    assert code.co_consts == (None, 5, True)
    assert code.co_varnames == ("a", "b")


def test_raw_fields_are_exactly_what_replace_accepts_in_this_interpreter() -> None:
    template = compiled(ADD)
    accepted = set()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)  # co_lnotab
        for name in dir(template):
            if name.startswith("co_"):
                try:
                    template.replace(**{name: getattr(template, name)})
                except TypeError:
                    continue
                accepted.add(name)

    assert set(RAW_FIELDS) == accepted
    assert len(RAW_FIELDS) == 18


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"co_code": "80"}, "co_code"),
        ({"co_nlocals": 5}, "co_nlocals"),
        ({"co_argcount": 3}, "co_varnames"),
        ({"co_stacksize": -1}, "co_stacksize"),
    ],
    ids=["half a code unit", "nlocals that disagrees with varnames", "more parameters than locals", "negative stack"],
)
def test_fields_that_cpython_refuses_raise_its_error(change: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        build_raw(as_raw_fields(compiled(ADD)) | change)
