"""Input validation: range checks, logical consistency and benchmark prompts."""

from __future__ import annotations

from .benchmarks import BENCHMARKS

RATIO_FIELDS = (
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
NON_NEGATIVE_FIELDS = (
    "daily_customers",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)
SCENARIO_RANGES: dict[str, tuple[float, float]] = {
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.5, 2.0),
}


def validate_project(project) -> list[str]:
    """Return validation messages. Messages starting with 'ERROR:' are blocking."""
    messages: list[str] = []

    def error(text: str) -> None:
        messages.append(f"ERROR: {text}")

    def warning(text: str) -> None:
        messages.append(f"WARNING: {text}")

    if not project.name:
        error("project name must not be empty")
    if not -180.0 <= project.longitude <= 180.0:
        error("longitude must be within [-180, 180]")
    if not -90.0 <= project.latitude <= 90.0:
        error("latitude must be within [-90, 90]")
    if project.avg_item_price <= 0:
        error("average item price must be greater than 0")
    for field in NON_NEGATIVE_FIELDS:
        if getattr(project, field) < 0:
            error(f"{field} must be non-negative")
    if not 0.0 <= project.conversion_rate <= 1.0:
        error("conversion rate must be within [0, 1]")
    if project.initial_investment <= 0:
        error("initial investment must be greater than 0")

    for field in RATIO_FIELDS:
        value = getattr(project, field)
        if not 0.0 <= value <= 1.0:
            error(f"{field} must be within [0, 1]")
        else:
            low, high = BENCHMARKS[field]
            if value < low or value > high:
                warning(
                    f"{field} = {value:.1%} is outside the industry benchmark "
                    f"{low:.0%}-{high:.0%}"
                )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        error("variable cost ratios add up to 100% or more; no contribution margin remains")
    elif variable_ratio >= 0.85:
        warning("variable cost ratios leave less than 15% contribution margin")

    if project.categories:
        if any(v < 0 for v in project.categories.values()):
            error("category ratios must be non-negative")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warning(f"category ratios sum to {total:.1%}, expected 100%")
    else:
        warning("no category structure provided")

    if project.conversion_rate > 0 and project.daily_customers == 0:
        warning("conversion rate is positive but daily customers is 0; no orders can be generated")

    for key, (low, high) in SCENARIO_RANGES.items():
        value = project.scenario.get(key)
        if value is not None and not low <= value <= high:
            error(f"scenario parameter {key} must be within [{low}, {high}]")

    return messages


def has_errors(messages: list[str]) -> bool:
    return any(message.startswith("ERROR:") for message in messages)


def raise_if_invalid(project) -> list[str]:
    """Validate and raise ValueError when blocking errors exist."""
    messages = validate_project(project)
    errors = [m for m in messages if m.startswith("ERROR:")]
    if errors:
        raise ValueError("; ".join(errors))
    return messages
