import csv

from conftest import (
    THREE_TASKS_CSV,
    client,
    _assert_error_response,
    _assert_file_unchanged,
    _copy_fixture,
    _get_file_checksum,
    _patch_contexts,
    _patch_description,
    _patch_description_body,
    _patch_starred,
    _read_task_body,
)

STARRED_TASK_CSV = "tests/data/acceptance_task_edits_starred_task_is_reported.csv"
STARRING_IDEMPOTENT_CSV = "tests/data/acceptance_task_edits_starring_is_idempotent.csv"
MALFORMED_STARRED_CSV = "tests/data/acceptance_task_edits_malformed_starred_body_is_rejected.csv"
CONTEXTS_WRITTEN_CSV = "tests/data/acceptance_task_edits_contexts_are_written.csv"
SHARED_CONTEXTS_CSV = "tests/data/contexts.csv"


def _assert_description_written(csv_path, task_id, text):
    """Send a description and check that the confirmation carries it."""
    response = _patch_description(csv_path, task_id, text)

    assert response.status_code == 200
    assert response.json() == {"id": task_id, "description": text}


def _assert_description_reads_back(csv_path, task_id, text):
    """Write a description and check that a later read returns it."""
    _assert_description_written(csv_path, task_id, text)

    assert _read_task_body(csv_path, task_id)["description"] == text


def test_description_is_written_verbatim(tmp_path):
    """A written description reads back unchanged, markdown and line breaks included."""
    csv_path = _copy_fixture(THREE_TASKS_CSV, tmp_path)
    text = "Line one\n- [ ] two\n\n**bold** and _italic_"

    _assert_description_reads_back(csv_path, 2, text)

    with open(csv_path, newline="") as file:
        stored = list(csv.DictReader(file))
    assert stored[0]["description"] == text


def test_empty_description_is_rejected(tmp_path):
    """An empty or whitespace-only description is refused and the text survives."""
    csv_path = _copy_fixture(THREE_TASKS_CSV, tmp_path)
    before = _read_task_body(csv_path, 2)["description"]

    for text in ("", "   ", "\n\t "):
        response = _patch_description(csv_path, 2, text)

        _assert_error_response(response, 400)

    assert _read_task_body(csv_path, 2)["description"] == before


def test_description_unknown_task_returns_404(tmp_path):
    """A write for a missing task is refused instead of silently succeeding."""
    csv_path = _copy_fixture(THREE_TASKS_CSV, tmp_path)

    response = _patch_description(csv_path, 999, "x")

    _assert_error_response(response, 404)


def test_description_whitespace_is_preserved(tmp_path):
    """Padded text survives the write and comes back from a later read."""
    csv_path = _copy_fixture(THREE_TASKS_CSV, tmp_path)
    text = "\t  Buy milk\n- [ ] eggs  \t\n"

    _assert_description_reads_back(csv_path, 2, text)


def test_backslash_and_n_are_ordinary_text(tmp_path):
    """A backslash and an n are stored as two characters, not as a line break."""
    csv_path = _copy_fixture(THREE_TASKS_CSV, tmp_path)
    text = "one\\ntwo"

    _assert_description_reads_back(csv_path, 2, text)


def test_unknown_task_takes_precedence_over_an_empty_description(tmp_path):
    """A missing task answers 404 before the text is refused."""
    csv_path = _copy_fixture(THREE_TASKS_CSV, tmp_path)

    for text in ("", "   ", "\n\t "):
        response = _patch_description(csv_path, 999, text)

        _assert_error_response(response, 404)


def test_malformed_description_body_is_rejected(tmp_path):
    """A body without the text, or with a non-string, is refused."""
    csv_path = _copy_fixture(THREE_TASKS_CSV, tmp_path)
    previous = _read_task_body(csv_path, 2)["description"]

    for payload in ({}, {"description": 123}, {"description": None}):
        response = _patch_description_body(csv_path, 2, payload)

        _assert_error_response(response, 422)

    assert _read_task_body(csv_path, 2)["description"] == previous


def test_contexts_are_written(tmp_path):
    """A contexts write returns the new IDs sorted, and a later read reports them."""
    csv_path = _copy_fixture(CONTEXTS_WRITTEN_CSV, tmp_path)

    response = _patch_contexts(csv_path, 1, ["chores", "casa"], SHARED_CONTEXTS_CSV)

    assert response.status_code == 200
    assert response.json() == {"id": 1, "contexts": ["casa", "chores"]}
    assert _read_task_body(csv_path, 1)["contexts"] == ["casa", "chores"]


def test_starred_task_is_reported(tmp_path):
    """A starred write returns the new flag and a later read reports it."""
    csv_path = _copy_fixture(STARRED_TASK_CSV, tmp_path)

    response = _patch_starred(csv_path, 1, True)

    assert response.status_code == 200
    assert response.json() == {"id": 1, "starred": True}
    assert _read_task_body(csv_path, 1)["starred"] is True


def test_starring_is_idempotent(tmp_path):
    """Writing the same starred value twice returns the same confirmation each time."""
    csv_path = _copy_fixture(STARRING_IDEMPOTENT_CSV, tmp_path)

    first = _patch_starred(csv_path, 1, True)
    second = _patch_starred(csv_path, 1, True)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == {"id": 1, "starred": True}
    assert second.json() == first.json()
    assert _read_task_body(csv_path, 1)["starred"] is True


def test_star_unknown_task_returns_404(tmp_path):
    """A starred write for a missing task is refused instead of silently succeeding."""
    csv_path = _copy_fixture(THREE_TASKS_CSV, tmp_path)

    response = _patch_starred(csv_path, 999, True)

    _assert_error_response(response, 404)


def test_malformed_starred_body_is_rejected(tmp_path):
    """A body without the flag, or with a non-boolean, is refused and the flag survives."""
    csv_path = _copy_fixture(MALFORMED_STARRED_CSV, tmp_path)
    checksum = _get_file_checksum(str(csv_path))
    previous = _read_task_body(csv_path, 1)["starred"]

    for payload in ({}, {"starred": None}, {"starred": "yes"}, {"starred": 1}):
        response = client.patch(f"/api/task/1/starred?csv={csv_path}", json=payload)

        _assert_error_response(response, 422)

    assert _read_task_body(csv_path, 1)["starred"] == previous
    _assert_file_unchanged(str(csv_path), checksum)
