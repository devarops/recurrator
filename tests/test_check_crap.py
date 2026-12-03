import importlib.util
import json
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).parent.parent / "src" / "check_crap.py"


def _load() -> Any:
    """Load the checker script, which lives outside the package."""
    spec = importlib.util.spec_from_file_location("check_crap", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_crap = _load()


def test_crap_score_of_a_fully_covered_function_is_its_complexity() -> None:
    assert check_crap.crap_score(10, 1.0) == 10


def test_crap_score_at_zero_coverage_squares_the_complexity() -> None:
    assert check_crap.crap_score(10, 0.0) == 110


def test_coverage_fraction_counts_only_the_lines_inside_the_span() -> None:
    assert check_crap.coverage_fraction([1, 3, 9], [2, 4, 10], 1, 4) == 0.5


def test_coverage_fraction_of_a_body_with_no_statements_is_one() -> None:
    assert check_crap.coverage_fraction([], [], 4, 4) == 1.0


def _write_source(tmp_path: Path) -> Path:
    """Write a module with a method and a closure under a package directory."""
    source = tmp_path / "pkg"
    source.mkdir()
    (source / "mod.py").write_text(
        "class Demo:\n"
        "    def risky(self, value):\n"
        "        if value:\n"
        "            return 1\n"
        "        return 2\n"
        "\n"
        "\n"
        "def outer(values):\n"
        "    def inner(value):\n"
        "        return value + 1\n"
        "\n"
        "    return [inner(value) for value in values]\n"
    )
    return source


def test_collect_scores_methods_and_closures_but_not_the_class(tmp_path: Path) -> None:
    source = _write_source(tmp_path)
    document = {
        "files": {
            str(source / "mod.py"): {
                "executed_lines": [2, 3, 4, 8, 9, 10, 12],
                "missing_lines": [5],
            }
        }
    }

    scores = {score.name: score for score in check_crap.collect(source, document)}

    assert set(scores) == {"Demo.risky", "outer", "outer.inner"}
    assert scores["Demo.risky"].complexity == 2
    assert scores["Demo.risky"].coverage == 0.75


def test_collect_treats_an_unmeasured_file_as_uncovered(tmp_path: Path) -> None:
    source = _write_source(tmp_path)

    scores = {score.name: score for score in check_crap.collect(source, {"files": {}})}

    assert scores["Demo.risky"].coverage == 0.0
    assert scores["Demo.risky"].crap == check_crap.crap_score(2, 0.0)


def _run(tmp_path: Path, threshold: str) -> int:
    """Run the checker over the sample package and return its exit status."""
    source = _write_source(tmp_path)
    report = tmp_path / "coverage.json"
    report.write_text(
        json.dumps(
            {
                "files": {
                    str(source / "mod.py"): {
                        "executed_lines": [2, 3, 4, 8, 9, 10, 12],
                        "missing_lines": [5],
                    }
                }
            }
        )
    )
    return check_crap.main(
        ["--coverage", str(report), "--source", str(source), "--threshold", threshold]
    )


def test_main_fails_when_a_function_is_above_the_threshold(tmp_path: Path, capsys: Any) -> None:
    assert _run(tmp_path, "2") == 1

    assert "Demo.risky" in capsys.readouterr().out


def test_main_passes_when_every_function_is_at_or_below_the_threshold(tmp_path: Path) -> None:
    assert _run(tmp_path, "8") == 0


def test_main_uses_eight_as_the_default_threshold(tmp_path: Path, monkeypatch: Any) -> None:
    report = tmp_path / "coverage.json"
    report.write_text(json.dumps({"files": {}}))

    def status(crap: float) -> int:
        monkeypatch.setattr(
            check_crap,
            "collect",
            lambda *_: [check_crap.Score(crap, 8, 1.0, "mod.py", "risky", 1)],
        )
        return check_crap.main(["--coverage", str(report), "--source", str(tmp_path)])

    assert status(8.0) == 0
    assert status(8.01) == 1


def test_main_reports_a_missing_coverage_report(tmp_path: Path, capsys: Any) -> None:
    missing = tmp_path / "absent.json"

    status = check_crap.main(["--coverage", str(missing), "--source", str(tmp_path)])

    assert status == 2
    assert "run make coverage first" in capsys.readouterr().err
