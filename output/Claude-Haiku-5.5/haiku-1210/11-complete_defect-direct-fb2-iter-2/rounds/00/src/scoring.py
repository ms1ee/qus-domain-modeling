"""Local scoring: runs the unit tests per module and computes pass rates and total score."""

import datetime
import importlib.util
import json
import os
import unittest
from typing import Any, Dict, List, Optional

TEST_FILE_PREFIX = "test_"
TEST_FILE_SUFFIX = ".py"


def discover_test_files(tests_dir: str) -> List[str]:
    """Return sorted names of test files (test_*.py) in tests_dir."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        name
        for name in os.listdir(tests_dir)
        if name.startswith(TEST_FILE_PREFIX) and name.endswith(TEST_FILE_SUFFIX)
    )


def module_name_from_file(file_name: str) -> str:
    """Map a test file name such as 'test_utils.py' to the module key 'utils'."""
    return file_name[len(TEST_FILE_PREFIX):-len(TEST_FILE_SUFFIX)]


def _load_test_module(path: str, name: str):
    """Load a test module from a file path."""
    spec = importlib.util.spec_from_file_location(f"scoring_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load test file: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_module_tests(path: str, name: str) -> Dict[str, Any]:
    """Run all tests of one test file and return a summary dictionary."""
    try:
        module = _load_test_module(path, name)
    except Exception as exc:  # noqa: BLE001 - report any import failure
        return {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "pass_rate": 0.0,
            "score": 0.0,
            "error": f"{type(exc).__name__}: {exc}",
            "failures": [],
        }

    loader = unittest.TestLoader()
    suite = loader.loadTestsFromModule(module)
    result = unittest.TestResult()
    suite.run(result)

    total = result.testsRun
    bad = result.failures + result.errors
    failed = len(bad)
    passed = total - failed
    pass_rate = (passed / total) if total else 0.0
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": round(pass_rate, 4),
        "score": round(pass_rate * 100, 2),
        "error": None,
        "failures": [str(case) for case, _ in bad],
    }


def compute_report(tests_dir: str, user_id: Optional[str] = None,
                   name: Optional[str] = None) -> Dict[str, Any]:
    """Run every test module in tests_dir and build a score report.

    Each module's score is its pass rate (0-100). The total score is the
    average of module scores, giving every module equal weight.
    """
    modules: Dict[str, Any] = {}
    for file_name in discover_test_files(tests_dir):
        key = module_name_from_file(file_name)
        modules[key] = run_module_tests(os.path.join(tests_dir, file_name), key)

    if modules:
        total_score = round(
            sum(info["score"] for info in modules.values()) / len(modules), 2
        )
    else:
        total_score = 0.0

    return {
        "identity": {"user_id": user_id, "name": name},
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_score": total_score,
    }


def format_report(report: Dict[str, Any]) -> str:
    """Render a score report as human-readable text."""
    identity = report["identity"]
    lines = [
        "=" * 60,
        "Local Score Report",
        f"User ID : {identity.get('user_id') or '-'}",
        f"Name    : {identity.get('name') or '-'}",
        f"Time    : {report['timestamp']}",
        "=" * 60,
    ]
    if not report["modules"]:
        lines.append("No test modules found.")
    for key, info in report["modules"].items():
        lines.append(
            f"[{key}] score={info['score']:.2f} "
            f"passed={info['passed']}/{info['total']} "
            f"failed={info['failed']}"
        )
        if info.get("error"):
            lines.append(f"    load error: {info['error']}")
        for failure in info.get("failures", []):
            lines.append(f"    FAILED: {failure}")
    lines.append("-" * 60)
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(report: Dict[str, Any], output_path: str) -> None:
    """Write the report as JSON to output_path, creating parent directories."""
    directory = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(directory, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
