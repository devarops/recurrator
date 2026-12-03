"""Fail when a function's Change Risk Anti-Patterns (CRAP) score is too high.

CRAP joins two measurements of the same function::

    CRAP(m) = comp(m) ** 2 * (1 - cov(m)) ** 3 + comp(m)

``comp`` is the cyclomatic complexity and ``cov`` the fraction of the
function's executable lines that the tests ran. A complex function with weak
coverage is the expensive case; full coverage reduces the score to its plain
complexity.

``make coverage`` writes ``coverage.json``; this script reads that report and
radon's per-function complexity, prints every function above the threshold,
and exits non-zero when any function is above it.
"""

import argparse
import json
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

from radon.complexity import cc_visit  # type: ignore[import-untyped]

DEFAULT_COVERAGE = "coverage.json"
DEFAULT_SOURCE = "recurrator"
DEFAULT_THRESHOLD = 8.0


class Score(NamedTuple):
    """One function's CRAP score and the measurements behind it."""

    crap: float
    complexity: int
    coverage: float
    path: str
    name: str
    lineno: int


def crap_score(complexity: int, coverage: float) -> float:
    """Return the CRAP score of one function."""
    return complexity**2 * (1 - coverage) ** 3 + complexity


def coverage_fraction(
    executed_lines: Iterable[int],
    missing_lines: Iterable[int],
    lineno: int,
    endline: int,
) -> float:
    """Return the covered fraction of a function's executable lines.

    Only lines inside ``lineno``..``endline`` count, so a function is scored
    on its own body and not on its file. A body with no executable lines is
    fully covered: it has nothing left to test.
    """
    executed = set(executed_lines)
    inside = {line for line in executed | set(missing_lines) if lineno <= line <= endline}
    if not inside:
        return 1.0
    return len(executed & inside) / len(inside)


def _functions(blocks: Iterable[Any], prefix: str = "") -> Iterator[tuple[Any, str]]:
    """Yield every function, method, and closure with its qualified name.

    A class is not a function; its complexity sums its methods and would
    score the class body twice. The class's methods are already separate
    entries in radon's block list, so a class is skipped here.
    """
    for block in blocks:
        if hasattr(block, "methods"):
            continue
        name = f"{prefix}{block.fullname}"
        yield block, name
        yield from _functions(block.closures, f"{name}.")


def _coverage_index(document: dict[str, Any]) -> dict[Path, Any]:
    """Map each measured file to its coverage entry, by resolved path."""
    return {Path(name).resolve(): data for name, data in document["files"].items()}


def collect(source_dir: Path, coverage_document: dict[str, Any]) -> list[Score]:
    """Return one score per function under ``source_dir``.

    A source file that the coverage report never measured counts as fully
    uncovered: a function the tests never imported is the risk CRAP exists to
    surface, so it must not vanish from the report.
    """
    index = _coverage_index(coverage_document)
    results: list[Score] = []
    for path in sorted(source_dir.rglob("*.py")):
        data = index.get(path.resolve())
        for block, name in _functions(cc_visit(path.read_text(encoding="utf-8"))):
            fraction = (
                0.0
                if data is None
                else coverage_fraction(
                    data["executed_lines"],
                    data["missing_lines"],
                    block.lineno,
                    block.endline,
                )
            )
            results.append(
                Score(
                    crap=crap_score(block.complexity, fraction),
                    complexity=block.complexity,
                    coverage=fraction,
                    path=str(path),
                    name=name,
                    lineno=block.lineno,
                )
            )
    return results


def _print_report(results: list[Score], threshold: float) -> None:
    """Print the functions above the threshold, worst first."""
    offending = [score for score in results if score.crap > threshold]
    if not offending:
        print(f"All {len(results)} functions are at or below the CRAP threshold of {threshold:g}.")
        return
    print(f"{'CRAP':>7}  {'CC':>3}  {'Coverage':>8}  Function")
    for score in offending:
        location = f"{score.path}:{score.lineno}"
        print(
            f"{score.crap:7.2f}  {score.complexity:3d}  "
            f"{score.coverage:7.1%}  {location} {score.name}"
        )
    print(f"{len(offending)} function(s) above the CRAP threshold of {threshold:g}.")


def main(argv: list[str] | None = None) -> int:
    """Report the CRAP scores and return a non-zero status on high risk."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--coverage", default=DEFAULT_COVERAGE, help="coverage.py JSON report")
    parser.add_argument("--source", default=DEFAULT_SOURCE, help="package directory to score")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    args = parser.parse_args(argv)

    try:
        document = json.loads(Path(args.coverage).read_text())
    except FileNotFoundError:
        print(f"{args.coverage} not found; run make coverage first.", file=sys.stderr)
        return 2

    results = collect(Path(args.source), document)
    results.sort(key=lambda score: score.crap, reverse=True)
    _print_report(results, args.threshold)
    return 1 if any(score.crap > args.threshold for score in results) else 0


if __name__ == "__main__":
    sys.exit(main())
