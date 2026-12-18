"""Input validation: range checks, logical consistency and industry benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Dict, List

if TYPE_CHECKING:  # pragma: no cover
    from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    """Valid range and industry benchmark for a numeric project metric."""

    metric_name: str
    min_value: float
    max_value: float
    benchmark_value: float
    unit: str = ""


RULES: Dict[str, ValidationRule] = {
    rule.metric_name: rule
    for rule in [
        ValidationRule("longitude", -180.0, 180.0, 0.0, "degree"),
        ValidationRule("latitude", -90.0, 90.0, 0.0, "degree"),
        ValidationRule("avg_item_price", 5.0, 500.0, 45.0, "per order"),
        ValidationRule("daily_customers", 50.0, 50000.0, 1500.0, "persons/day"),
        ValidationRule("conversion_rate", 0.05, 1.0, 0.60, "ratio"),
        ValidationRule("ingredient_cost_ratio", 0.10, 0.60, 0.35, "ratio of price"),
        ValidationRule("packaging_cost_ratio", 0.0, 0.10, 0.03, "ratio of price"),
        ValidationRule("monthly_rent", 0.0, 500000.0, 30000.0, "per month"),
        ValidationRule("monthly_labor_cost", 0.0, 500000.0, 60000.0, "per month"),
        ValidationRule("monthly_marketing_cost", 0.0, 200000.0, 8000.0, "per month"),
        ValidationRule("commission_rate", 0.0, 0.30, 0.05, "ratio of price"),
        ValidationRule("platform_fee_rate", 0.0, 0.10, 0.006, "ratio of price"),
        ValidationRule("initial_investment", 0.0, 10000000.0, 500000.0, "one-off"),
    ]
}

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "business district",
    "office",
    "residential",
    "university",
    "school",
    "scenic",
    "transport hub",
    "mixed",
)

INFO = "INFO"
WARNING = "WARNING"
ERROR = "ERROR"


def _msg(level: str, text: str) -> str:
    return f"{level}: {text}"


def check_range(metric: str, value: float) -> List[str]:
    """Range-check a single metric; returns a list of messages (empty if valid)."""
    rule = RULES.get(metric)
    if rule is None:
        return []
    messages: List[str] = []
    if value < rule.min_value or value > rule.max_value:
        messages.append(
            _msg(
                ERROR,
                f"{metric}={value} is outside the valid range "
                f"[{rule.min_value}, {rule.max_value}]",
            )
        )
    return messages


def benchmark_check(metric: str, value: float) -> List[str]:
    """Compare a metric to its industry benchmark and report notable deviations."""
    rule = RULES.get(metric)
    if rule is None or rule.benchmark_value <= 0:
        return []
    if value > rule.benchmark_value * 2:
        return [
            _msg(
                WARNING,
                f"[benchmark] {metric}={value} is more than twice the industry "
                f"benchmark ({rule.benchmark_value})",
            )
        ]
    if value < rule.benchmark_value * 0.5 and value > 0:
        return [
            _msg(
                INFO,
                f"[benchmark] {metric}={value} is well below the industry "
                f"benchmark ({rule.benchmark_value})",
            )
        ]
    return []


def validate_project(project: "Project") -> List[str]:
    """Validate a project. Returns messages prefixed with ERROR / WARNING / INFO."""
    messages: List[str] = []

    if not (project.name or "").strip():
        messages.append(_msg(ERROR, "project name must not be empty"))

    for metric in RULES:
        value = float(getattr(project, metric, 0.0) or 0.0)
        messages.extend(check_range(metric, value))
        messages.extend(benchmark_check(metric, value))

    # Category proportions
    if not project.categories:
        messages.append(_msg(WARNING, "no category composition provided"))
    else:
        for cat_name, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                messages.append(
                    _msg(ERROR, f"category '{cat_name}' proportion {ratio} must be within [0, 1]")
                )
        total = project.category_proportion_sum()
        if abs(total - 1.0) > 0.01:
            messages.append(
                _msg(ERROR, f"category proportions sum to {total:.3f}; they must sum to 1.0")
            )

    # Logical consistency of variable cost ratios
    variable_ratio = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if variable_ratio >= 0.9:
        messages.append(
            _msg(
                ERROR,
                f"variable cost ratios total {variable_ratio:.0%} of price, leaving almost "
                "no contribution margin",
            )
        )
    elif variable_ratio >= 0.7:
        messages.append(
            _msg(WARNING, f"variable cost ratios total {variable_ratio:.0%} of price, which is high")
        )

    if project.ingredient_cost_ratio > 0 and project.avg_item_price <= 0:
        messages.append(_msg(WARNING, "average item price is not set"))
    if project.conversion_rate <= 0:
        messages.append(_msg(WARNING, "order conversion rate is not set; orders will be zero"))
    if project.daily_customers <= 0:
        messages.append(_msg(WARNING, "daily passing customer flow is not set; orders will be zero"))
    if project.longitude == 0.0 and project.latitude == 0.0:
        messages.append(_msg(WARNING, "store location coordinates are not set"))
    if not (project.city or "").strip():
        messages.append(_msg(WARNING, "city is not set"))
    circle = (project.business_circle_type or "").strip().lower()
    if circle and not any(key in circle for key in KNOWN_BUSINESS_CIRCLE_TYPES):
        messages.append(
            _msg(
                WARNING,
                f"business district type '{project.business_circle_type}' is not a recognized "
                "type; default exposure rate will be used",
            )
        )
    return messages


def has_errors(messages: List[str]) -> bool:
    """Return True if any message is an ERROR."""
    return any(m.startswith(ERROR) for m in messages)
