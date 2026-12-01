"""Check that every acceptance criterion follows the BDD-shaped spec rule.

Each description names one scenario in three labelled sections: one ``Given:``,
one ``When:``, and one or more ``Then:``. ``And:`` continues ``Given:`` or
``Then:`` but never ``When:``, so a scenario has a single event. Every line of
the ``Then:`` section names an artifact of the public interface: a response,
status, body, field, header, schema, or the OpenAPI document.
"""

import glob
import re
import sys
import tomllib
from typing import Any

LABELS = ("Given", "When", "Then", "And")
OBSERVABLE = re.compile(
    r"\b(response|status|body|field|fields|header|headers|schema|schemas|openapi)\b"
    r"|\b[1-5]\d\d\b",
    re.IGNORECASE,
)


def _read(path: str) -> list[dict[str, Any]]:
    """Return the criteria of one spec file."""
    with open(path, "rb") as file:
        document: dict[str, Any] = tomllib.load(file)
    return list(document["criteria"])


def _sections(description: str) -> list[tuple[str, str]]:
    """Return each labelled section of a description with its body.

    A line without a label continues the previous section, so the prose wraps
    at the repository's line length without adding steps.
    """
    sections: list[tuple[str, str]] = []
    for line in description.strip().splitlines():
        text = line.strip()
        if not text:
            continue
        label, separator, body = text.partition(":")
        if separator and label in LABELS:
            if not body.strip():
                raise ValueError(f"a label with no body: {text!r}")
            sections.append((label, body.strip()))
        elif sections:
            label, previous = sections[-1]
            sections[-1] = (label, f"{previous} {text}")
        else:
            raise ValueError(f"unlabelled line: {text!r}")
    return sections


def _check(description: str) -> list[str]:
    """Return every problem in one description."""
    try:
        sections = _sections(description)
    except ValueError as error:
        return [str(error)]

    problems: list[str] = []
    labels = [label for label, _ in sections]
    order = [label for label in labels if label != "And"]
    if not order or order[0] != "Given":
        problems.append("the first line must be Given:")
    if labels.count("Given") != 1:
        problems.append("a criterion has exactly one Given:")
    if labels.count("When") != 1:
        problems.append("a criterion has exactly one When:")
    if labels.count("Then") < 1:
        problems.append("a criterion has at least one Then:")
    if order != ["Given", "When", *["Then"] * order.count("Then")]:
        problems.append("the sections must run Given, When, Then")

    section = ""
    for label, body in sections:
        if label == "And":
            if not section:
                problems.append("And: cannot open a criterion")
            if section == "When":
                problems.append("And: cannot continue When:")
            if section == "Then" and not OBSERVABLE.search(body):
                problems.append(f"a Then: line names no public-interface artifact: {body!r}")
            continue
        if label == "Then" and not OBSERVABLE.search(body):
            problems.append(f"a Then: line names no public-interface artifact: {body!r}")
        section = label

    return problems


def main() -> int:
    """Check every top-level spec and report each problem."""
    failures = 0
    for path in sorted(glob.glob("specs/*.spec.toml")):
        for index, criterion in enumerate(_read(path), start=1):
            for problem in _check(criterion["description"]):
                print(f"{path}: criterion {index}: {problem}")
                failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
