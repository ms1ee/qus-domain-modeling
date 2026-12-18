"""Parameter range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

from dataclasses import dataclass

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    """Allowed range and consistency prompt for one numeric parameter."""

    parameter_name: str
    min_value: float
    max_value: float
    consistency_prompt: str


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry benchmark for a key metric."""

    metric_name: str
    value: float
    source: str


VALIDATION_RULES: tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be a valid WGS-84 value."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be a valid WGS-84 value."),
    ValidationRule(
        "avg_item_price", 1.0, 500.0,
        "The average item price is unusual for a chain restaurant; please double-check it.",
    ),
    ValidationRule(
        "daily_customers", 0.0, 100000.0,
        "Passing customer volume should match the catchment size of the location.",
    ),
    ValidationRule(
        "conversion_rate", 0.0, 1.0,
        "Order conversion base rate is usually between 10% and 40%.",
    ),
    ValidationRule(
        "ingredient_cost_ratio", 0.05, 0.80,
        "Ingredient cost ratio is typically between 25% and 45% of revenue.",
    ),
    ValidationRule(
        "packaging_cost_ratio", 0.0, 0.30,
        "Packaging cost ratio is typically between 2% and 8% of revenue.",
    ),
    ValidationRule(
        "monthly_rent", 0.0, 1000000.0,
        "Monthly rent should be consistent with the store area and district.",
    ),
    ValidationRule(
        "monthly_labor_cost", 0.0, 1000000.0,
        "Core labor cost should be consistent with the planned staffing model.",
    ),
    ValidationRule(
        "monthly_marketing_cost", 0.0, 500000.0,
        "Marketing expense should be consistent with the planned campaign budget.",
    ),
    ValidationRule(
        "commission_rate", 0.0, 0.30,
        "Delivery commission rates are usually between 0% and 25%.",
    ),
    ValidationRule(
        "platform_fee_rate", 0.0, 0.30,
        "Platform fee rates are usually between 0% and 25%.",
    ),
    ValidationRule(
        "initial_investment", 0.0, 50000000.0,
        "Initial investment should include fit-out, equipment and opening costs.",
    ),
    ValidationRule(
        "subsidy_rate", 0.0, 0.50,
        "Platform subsidy rates above 10% sharply erode unit margins.",
    ),
    ValidationRule(
        "price_elasticity", 0.0, 5.0,
        "Price elasticity of demand is usually between 0.5 and 3.0.",
    ),
    ValidationRule(
        "category_influence_factor", 0.5, 1.5,
        "Category influence factors far from 1.0 imply a major menu change.",
    ),
)

RULES_BY_NAME: dict[str, ValidationRule] = {rule.parameter_name: rule for rule in VALIDATION_RULES}

BENCHMARKS: dict[str, BenchmarkValue] = {
    "gross_profit_margin": BenchmarkValue(
        "gross_profit_margin", 65.0,
        "Rule of thumb for Chinese chain restaurants (percent of revenue)",
    ),
    "labor_cost_ratio": BenchmarkValue(
        "labor_cost_ratio", 25.0,
        "Rule of thumb for chain restaurants (percent of revenue)",
    ),
    "rent_cost_ratio": BenchmarkValue(
        "rent_cost_ratio", 10.0,
        "Rule of thumb for chain restaurants (percent of revenue)",
    ),
    "payback_period_months": BenchmarkValue(
        "payback_period_months", 24.0,
        "Typical investor payback expectation for store openings (months)",
    ),
}


def check_parameter(parameter_name: str, value: float) -> str | None:
    """Return an error message when ``value`` is outside the allowed range, otherwise None."""
    rule = RULES_BY_NAME.get(parameter_name)
    if rule is None:
        return None
    if value < rule.min_value or value > rule.max_value:
        return (
            f"{parameter_name} must be between {rule.min_value:g} and {rule.max_value:g} "
            f"(got {value:g})."
        )
    return None


def validate_project(project: Project) -> list[str]:
    """Validate a project and return messages prefixed with ERROR or WARNING.

    An empty list means the project passed all checks.
    """
    messages: list[str] = []

    for rule in VALIDATION_RULES:
        value = float(getattr(project, rule.parameter_name))
        problem = check_parameter(rule.parameter_name, value)
        if problem:
            messages.append(f"ERROR: {problem}")

    if not project.categories:
        messages.append("ERROR: at least one menu category is required.")
    else:
        total = sum(project.categories.values())
        if any(v < 0 for v in project.categories.values()):
            messages.append("ERROR: category proportions cannot be negative.")
        if abs(total - 1.0) > 0.01:
            messages.append(
                f"WARNING: category proportions sum to {total:.3f}, expected 1.000."
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.85:
        messages.append(
            f"WARNING: variable cost ratios total {variable_ratio:.0%} of revenue, leaving little "
            "contribution margin. Check ingredient, packaging and channel fee inputs."
        )

    if project.subsidy_rate > 0.10:
        messages.append(
            f"WARNING: platform subsidy rate {project.subsidy_rate:.0%} is above the 10% "
            "guideline; unit margins may be severely reduced."
        )

    if project.initial_investment > 0 and project.monthly_rent > 0:
        ratio = project.monthly_rent * 12 / project.initial_investment
        if ratio > 1.0:
            messages.append(
                "WARNING: annual rent exceeds the initial investment; verify the rent and "
                "investment inputs are consistent."
            )

    return messages
