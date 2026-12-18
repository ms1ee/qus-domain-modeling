"""Range checks, logical consistency prompts and benchmark comparison."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from .benchmarks import BENCHMARKS, VALIDATION_RULES
from .project_models import Project


@dataclass
class ValidationReport:
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    benchmark_notes: List[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.errors

    def lines(self) -> List[str]:
        out: List[str] = []
        out.extend(f"ERROR: {e}" for e in self.errors)
        out.extend(f"WARNING: {w}" for w in self.warnings)
        out.extend(f"BENCHMARK: {b}" for b in self.benchmark_notes)
        return out


def _check_required_text(project: Project, report: ValidationReport) -> None:
    for attr in ("name", "city", "area", "business_circle_type"):
        if not str(getattr(project, attr, "")).strip():
            report.errors.append(f"{attr} must not be empty")


def _check_ranges(project: Project, report: ValidationReport) -> None:
    for name, rule in VALIDATION_RULES.items():
        value = float(getattr(project, name))
        if value != value:  # NaN
            report.errors.append(f"{name} is not a number")
            continue
        if value < rule.min_value or value > rule.max_value:
            report.errors.append(
                f"{name} = {value:g} is outside [{rule.min_value:g}, {rule.max_value:g}]: {rule.message}"
            )


def _check_consistency(project: Project, report: ValidationReport) -> None:
    if not project.categories:
        report.errors.append("at least one category proportion is required")
    else:
        ratios = list(project.categories.values())
        if any(r < 0 or r > 1 for r in ratios):
            report.errors.append("each category proportion must be between 0 and 1")
        total = sum(ratios)
        if abs(total - 1.0) > 0.01:
            report.warnings.append(
                f"category proportions sum to {total:.2f}, expected 1.00"
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        report.warnings.append(
            f"variable cost ratios consume {variable_ratio:.0%} of revenue; "
            "the store has almost no margin left for fixed costs"
        )
    if project.daily_customers * project.conversion_rate < 1:
        report.warnings.append(
            "expected daily in-store customers are below 1; check traffic and conversion inputs"
        )
    if project.initial_investment <= 0:
        report.warnings.append("initial investment is zero; payback period will be 0")
    if project.subsidy_rate > 0.20:
        report.warnings.append(
            f"platform subsidy rate {project.subsidy_rate:.0%} is unusually high"
        )
    if project.price_elasticity <= 0:
        report.warnings.append("price elasticity should normally be positive")


def build_benchmark_notes(project: Project) -> List[str]:
    notes: List[str] = []

    def compare(metric: str, actual: float, label: str, higher_is_worse: bool = True) -> None:
        bench = BENCHMARKS[metric].value
        if higher_is_worse:
            state = "above" if actual > bench else "within"
        else:
            state = "below" if actual < bench else "above"
        notes.append(f"{label}: {actual:.2%} is {state} the industry benchmark of {bench:.2%}")

    compare("ingredient_cost_ratio", project.ingredient_cost_ratio, "Ingredient cost ratio")
    compare("packaging_cost_ratio", project.packaging_cost_ratio, "Packaging cost ratio")
    compare("commission_rate", project.commission_rate, "Platform commission rate")
    compare("platform_fee_rate", project.platform_fee_rate, "Platform service fee rate")
    compare("conversion_rate", project.conversion_rate, "In-store conversion rate", higher_is_worse=False)
    price_bench = BENCHMARKS["avg_item_price"].value
    notes.append(
        f"Average item price: {project.avg_item_price:.2f} vs. benchmark {price_bench:.2f}"
    )
    return notes


def validate_project(project: Project) -> ValidationReport:
    report = ValidationReport()
    _check_required_text(project, report)
    _check_ranges(project, report)
    _check_consistency(project, report)
    report.benchmark_notes = build_benchmark_notes(project)
    return report
