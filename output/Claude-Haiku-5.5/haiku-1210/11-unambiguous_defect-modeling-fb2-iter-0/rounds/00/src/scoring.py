"""Local scoring: runs unit tests per module and produces a scoring report."""

import importlib.util
import io
import json
import re
import sys
import unittest
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
TESTS_DIR = PROJECT_ROOT / "tests"
REPORTS_DIR = PROJECT_ROOT / "reports"


@dataclass(frozen=True)
class ModuleSpec:
    name: str
    description: str
    test_file: str


@dataclass
class ModuleScore:
    name: str
    description: str
    testsRun: int
    testsPassed: int
    passRate: float
    score: float
    error: str = ""


@dataclass
class UserIdentity:
    employeeId: str
    name: str


@dataclass
class ScoringReport:
    totalScore: float
    generatedAt: datetime
    outputPath: str
    employeeId: str
    name: str
    moduleScores: List[ModuleScore] = field(default_factory=list)


MODULES: Tuple[ModuleSpec, ...] = (
    ModuleSpec(
        name="utils",
        description=(
            "Data processing module: numeric comparison, conditional filter, "
            "dynamic adder, unique extraction, recursive and batch replacement"
        ),
        test_file="test_utils.py",
    ),
)


def _ensure_paths() -> None:
    for path in (str(SRC_DIR), str(PROJECT_ROOT), str(TESTS_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)


def load_module_suite(spec: ModuleSpec) -> Tuple[Optional[unittest.TestSuite], str]:
    """Load the unit tests of a module.

    Returns (suite, "") on success, or (None, error_message) on failure.
    """
    _ensure_paths()
    path = TESTS_DIR / spec.test_file
    if not path.is_file():
        return None, f"test file not found: {path}"
    mod_name = f"_platform_tests_{path.stem}"
    module_spec = importlib.util.spec_from_file_location(mod_name, path)
    if module_spec is None or module_spec.loader is None:
        return None, f"cannot load test file: {path}"
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[mod_name] = module
    try:
        module_spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 - report any import failure
        sys.modules.pop(mod_name, None)
        return None, f"failed to import {path.name}: {exc}"
    suite = unittest.TestLoader().loadTestsFromModule(module)
    return suite, ""


def evaluate_modules(modules: Tuple[ModuleSpec, ...] = MODULES) -> List[ModuleScore]:
    """Run each module's tests and compute pass rate and weighted score."""
    weight = 100.0 / len(modules) if modules else 0.0
    scores: List[ModuleScore] = []
    for spec in modules:
        suite, error = load_module_suite(spec)
        if suite is None:
            scores.append(
                ModuleScore(spec.name, spec.description, 0, 0, 0.0, 0.0, error)
            )
            continue
        stream = io.StringIO()
        result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
        run = result.testsRun
        failed = len(result.failures) + len(result.errors)
        passed = run - failed
        rate = passed / run if run else 0.0
        scores.append(
            ModuleScore(
                name=spec.name,
                description=spec.description,
                testsRun=run,
                testsPassed=passed,
                passRate=round(rate, 4),
                score=round(rate * weight, 2),
                error="" if run else "no tests were found",
            )
        )
    return scores


def _safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", value.strip())
    return cleaned or "anonymous"


def generate_report(
    identity: UserIdentity,
    modules: Tuple[ModuleSpec, ...] = MODULES,
    output_dir: Path = REPORTS_DIR,
) -> ScoringReport:
    """Evaluate modules, write a JSON report and return the ScoringReport."""
    module_scores = evaluate_modules(modules)
    total = round(sum(s.score for s in module_scores), 2)
    generated_at = datetime.now()

    output_dir.mkdir(parents=True, exist_ok=True)
    file_name = (
        f"score_{_safe_name(identity.employeeId)}_"
        f"{generated_at.strftime('%Y%m%d_%H%M%S')}.json"
    )
    output_path = output_dir / file_name

    report = ScoringReport(
        totalScore=total,
        generatedAt=generated_at,
        outputPath=str(output_path),
        employeeId=identity.employeeId,
        name=identity.name,
        moduleScores=module_scores,
    )

    payload = {
        "employeeId": identity.employeeId,
        "name": identity.name,
        "totalScore": total,
        "generatedAt": generated_at.isoformat(timespec="seconds"),
        "moduleScores": [asdict(s) for s in module_scores],
    }
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
