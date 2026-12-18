"""Range checks, logical consistency prompts and industry benchmark comparison."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List

from .project_models import Project


@dataclass(frozen=True)
class BenchmarkValue:
    metric_name: str
    value: Decimal
    industry: str = "chain restaurant"


@dataclass(frozen=True)
class ValidationRule:
    metric_name: str
    min_value: Decimal
    max_value: Decimal
    consistency_prompt: str


BENCHMARKS: Dict[str, BenchmarkValue] = {
    "gross_profit_margin": BenchmarkValue("gross_profit_margin", Decimal("60")),
    "labor_cost_pct": BenchmarkValue("labor_cost_pct", Decimal("25")),
    "rent_cost_pct": BenchmarkValue("rent_cost_pct", Decimal("10")),
    "ingredient_cost_ratio": BenchmarkValue("ingredient_cost_ratio", Decimal("0.30")),
    "packaging_cost_ratio": BenchmarkValue("packaging_cost_ratio", Decimal("0.04")),
    "conversion_rate": BenchmarkValue("conversion_rate", Decimal("0.30")),
    "payback_period_months": BenchmarkValue("payback_period_months", Decimal("24")),
}

# Direction of a healthy metric: ">=" means higher is better.
BENCHMARK_DIRECTIONS: Dict[str, str] = {
    "gross_profit_margin": ">=",
    "labor_cost_pct": "<=",
    "rent_cost_pct": "<=",
    "ingredient_cost_ratio": "<=",
    "packaging_cost_ratio": "<=",
    "conversion_rate": ">=",
    "payback_period_months": "<=",
}

VALIDATION_RULES: List[ValidationRule] = [
    ValidationRule("avg_item_price", Decimal("5"), Decimal("300"),
                   "Check menu pricing: the average item price is outside the typical range."),
    ValidationRule("daily_customers", Decimal("10"), Decimal("5000"),
                   "Check the daily traffic estimate against nearby store data."),
    ValidationRule("conversion_rate", Decimal("0.05"), Decimal("0.80"),
                   "Check the in-store conversion assumption; typical values are 20%-40%."),
    ValidationRule("ingredient_cost_ratio", Decimal("0.15"), Decimal("0.50"),
                   "Ingredient cost ratio is atypical for a chain restaurant (usually 25%-40%)."),
    ValidationRule("packaging_cost_ratio", Decimal("0"), Decimal("0.10"),
                   "Packaging cost ratio is atypical (usually 2%-6%)."),
    ValidationRule("commission_rate", Decimal("0"), Decimal("0.25"),
                   "Delivery commission rate is atypical (usually 10%-20%)."),
    ValidationRule("platform_fee_rate", Decimal("0"), Decimal("0.25"),
                   "Platform fee rate is atypical; confirm the platform contract."),
    ValidationRule("monthly_rent", Decimal("0"), Decimal("500000"),
                   "Monthly rent is unusually high; confirm the lease amount."),
    ValidationRule("subsidy_rate", Decimal("0"), Decimal("0.30"),
                   "Platform subsidy rate above 30% is unlikely to be sustainable."),
    ValidationRule("price_elasticity", Decimal("0"), Decimal("3"),
                   "Price elasticity outside 0-3 is atypical for food delivery demand."),
]


def get_benchmarks() -> Dict[str, BenchmarkValue]:
    return dict(BENCHMARKS)


def validate_project(project: Project) -> List[str]:
    """Return human-readable range and consistency messages (empty list when clean)."""
    messages: List[str] = []
    for rule in VALIDATION_RULES:
        value = getattr(project, rule.metric_name, None)
        if value is None:
            continue
        number = float(value)
        if number < float(rule.min_value) or number > float(rule.max_value):
            messages.append(
                f"[RANGE] {rule.metric_name}={number:g} outside [{rule.min_value}, {rule.max_value}]. "
                f"{rule.consistency_prompt}"
            )

    if not project.categories:
        messages.append("[CONSISTENCY] No category composition provided; add category proportions.")
    else:
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            messages.append(
                f"[CONSISTENCY] Category proportions sum to {total:.2f}; expected 1.00. "
                "Adjust the category ratios so they add up to 100%."
            )

    variable_ratio = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                      + project.commission_rate + project.platform_fee_rate)
    if variable_ratio >= 0.9:
        messages.append(
            f"[CONSISTENCY] Variable cost ratios add up to {variable_ratio * 100:.1f}% of revenue, "
            "leaving almost no contribution margin."
        )
    if project.initial_investment > 0 and project.monthly_rent == 0:
        messages.append("[CONSISTENCY] Monthly rent is zero while an initial investment is recorded; "
                        "confirm the rent input.")
    if project.subsidy_rate > 0 and project.price_elasticity == 0:
        messages.append("[CONSISTENCY] Subsidy is set but price elasticity is zero; the subsidy will "
                        "have no demand effect.")
    return messages


def compare_with_benchmarks(project: Project, analysis_results: dict) -> List[str]:
    """Compare key metrics with industry benchmarks and return report lines."""
    metrics = [
        ("Gross profit margin (%)", "gross_profit_margin", analysis_results.get("gross_profit_margin", 0.0)),
        ("Labor cost (% of revenue)", "labor_cost_pct", analysis_results.get("labor_cost_pct", 0.0)),
        ("Rent cost (% of revenue)", "rent_cost_pct", analysis_results.get("rent_cost_pct", 0.0)),
        ("Ingredient cost ratio", "ingredient_cost_ratio", project.ingredient_cost_ratio),
        ("Packaging cost ratio", "packaging_cost_ratio", project.packaging_cost_ratio),
        ("In-store conversion rate", "conversion_rate", project.conversion_rate),
        ("Payback period (months)", "payback_period_months", analysis_results.get("payback_period_months", 0.0)),
    ]
    lines: List[str] = []
    for label, key, value in metrics:
        benchmark = BENCHMARKS[key]
        direction = BENCHMARK_DIRECTIONS[key]
        target = float(benchmark.value)
        value = float(value)
        if direction == ">=":
            status = "meets benchmark" if value >= target else "below benchmark"
        else:
            status = "meets benchmark" if value <= target else "above benchmark"
        lines.append(f"{label}: {value:.2f} (benchmark {direction} {target:g}, {benchmark.industry}) - {status}")
    return lines
