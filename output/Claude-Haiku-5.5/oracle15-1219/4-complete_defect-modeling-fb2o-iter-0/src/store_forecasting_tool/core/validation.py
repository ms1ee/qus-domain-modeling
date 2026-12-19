"""Parameter range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .project_models import NUMERIC_FIELDS, Project


@dataclass(frozen=True)
class ValidationRule:
    """Allowed range and industry benchmark for one numeric parameter."""

    field_name: str
    min_value: float
    max_value: float
    benchmark_value: Optional[float] = None
    description: str = ""


VALIDATION_RULES: Dict[str, ValidationRule] = {
    rule.field_name: rule
    for rule in (
        ValidationRule("avg_item_price", 5.0, 300.0, 35.0, "average item price (CNY)"),
        ValidationRule("daily_customers", 10.0, 10000.0, 1000.0, "daily exposure base (people/day)"),
        ValidationRule("conversion_rate", 0.01, 0.6, 0.25, "in-store conversion rate"),
        ValidationRule("ingredient_cost_ratio", 0.05, 0.7, 0.32, "ingredient cost ratio of revenue"),
        ValidationRule("packaging_cost_ratio", 0.0, 0.15, 0.05, "packaging cost ratio of revenue"),
        ValidationRule("commission_rate", 0.0, 0.3, 0.15, "platform commission rate"),
        ValidationRule("platform_fee_rate", 0.0, 0.1, 0.006, "payment/platform service fee rate"),
        ValidationRule("monthly_rent", 0.0, 300000.0, 25000.0, "monthly rent (CNY)"),
        ValidationRule("monthly_labor_cost", 0.0, 300000.0, 45000.0, "monthly core labor cost (CNY)"),
        ValidationRule("monthly_marketing_cost", 0.0, 100000.0, 6000.0, "monthly promotion cost (CNY)"),
        ValidationRule("initial_investment", 0.0, 5000000.0, 600000.0, "initial investment (CNY)"),
        ValidationRule("subsidy_rate", 0.0, 0.5, 0.05, "platform subsidy rate"),
        ValidationRule("price_elasticity", 0.0, 5.0, 1.5, "price elasticity coefficient"),
        ValidationRule("category_influence_factor", 0.1, 3.0, 1.0, "category influence factor"),
        ValidationRule("operating_days", 1.0, 31.0, 30.0, "operating days per month"),
        ValidationRule("latitude", -90.0, 90.0, None, "latitude"),
        ValidationRule("longitude", -180.0, 180.0, None, "longitude"),
    )
}


@dataclass
class ValidationResult:
    """Outcome of validating a project."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    benchmarks: List[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.errors


def check_field(field_name: str, value: object) -> List[str]:
    """Range-check a single parameter; return a list of error messages."""
    rule = VALIDATION_RULES.get(field_name)
    if rule is None:
        return []
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return [f"{field_name} must be a number"]
    if number != number:  # NaN check
        return [f"{field_name} must be a number"]
    if number < rule.min_value or number > rule.max_value:
        return [
            f"{field_name} must be within [{rule.min_value:g}, {rule.max_value:g}], got {number:g}"
        ]
    return []


def benchmark_note(field_name: str, value: float) -> Optional[str]:
    """Return a note when a value deviates strongly from its industry benchmark."""
    rule = VALIDATION_RULES.get(field_name)
    if rule is None or not rule.benchmark_value:
        return None
    benchmark = rule.benchmark_value
    deviation = (float(value) - benchmark) / benchmark
    if abs(deviation) > 0.5:
        return (
            f"{field_name} = {float(value):g} deviates {deviation:+.0%} from the industry "
            f"benchmark {benchmark:g}"
        )
    return None


def get_benchmark_text(field_name: str) -> str:
    """Human-readable range and benchmark for prompts."""
    rule = VALIDATION_RULES.get(field_name)
    if rule is None:
        return ""
    text = f"range {rule.min_value:g}~{rule.max_value:g}"
    if rule.benchmark_value is not None:
        text += f", benchmark {rule.benchmark_value:g}"
    return text


def validate_project(project: Project) -> ValidationResult:
    """Validate range, logical consistency and benchmarks of a project."""
    result = ValidationResult()

    if not project.name:
        result.errors.append("project name is required")
    if not project.city:
        result.warnings.append("city is empty")

    if not project.categories:
        result.errors.append("at least one category proportion is required")
    else:
        if any(value < 0 for value in project.categories.values()):
            result.errors.append("category proportions must not be negative")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            result.warnings.append(
                f"category proportions sum to {total:.2%}, expected 100%"
            )

    for name in NUMERIC_FIELDS:
        value = getattr(project, name)
        result.errors.extend(check_field(name, value))
        note = benchmark_note(name, value)
        if note:
            result.benchmarks.append(note)

    if project.latitude == 0.0 and project.longitude == 0.0:
        result.warnings.append("coordinates are (0, 0); please confirm the physical location")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.85:
        result.warnings.append(
            f"variable cost ratio is {variable_ratio:.1%}, leaving almost no contribution margin"
        )
    elif variable_ratio >= 0.7:
        result.warnings.append(
            f"variable cost ratio is {variable_ratio:.1%}, which is high for a chain restaurant"
        )

    if project.subsidy_rate > 0.2:
        result.warnings.append(
            f"platform subsidy rate {project.subsidy_rate:.0%} is unusually high"
        )
    if project.initial_investment == 0:
        result.warnings.append("initial investment is zero; payback period will be 0 months")
    if project.daily_customers > 0 and project.conversion_rate > 0.5:
        result.warnings.append("in-store conversion above 50% is rarely achieved in practice")

    return result
