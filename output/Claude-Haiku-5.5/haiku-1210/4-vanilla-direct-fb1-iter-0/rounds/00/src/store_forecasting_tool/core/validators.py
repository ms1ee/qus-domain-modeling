"""Range checks, logical consistency prompts and industry benchmark comparisons."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .project_models import Project

BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "office",
    "residential",
    "campus",
    "transport_hub",
    "tourist",
    "community",
    "other",
)

RANGE_RULES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 0.8),
    "packaging_cost_ratio": (0.0, 0.3),
    "monthly_rent": (0.0, 1000000.0),
    "monthly_labor_cost": (0.0, 2000000.0),
    "monthly_marketing_cost": (0.0, 1000000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 10000000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.5, 2.0),
}

# field -> (benchmark low, benchmark high, label)
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "avg_item_price": (20.0, 45.0, "average item price (CNY)"),
    "conversion_rate": (0.25, 0.45, "in-store conversion rate"),
    "ingredient_cost_ratio": (0.28, 0.35, "ingredient cost ratio"),
    "packaging_cost_ratio": (0.03, 0.06, "packaging cost ratio"),
    "commission_rate": (0.05, 0.10, "platform commission rate"),
    "platform_fee_rate": (0.05, 0.10, "platform service fee rate"),
}

GROSS_MARGIN_BENCHMARK = (55.0, 70.0)
RENT_RATIO_BENCHMARK = (0.05, 0.12)
LABOR_RATIO_BENCHMARK = (0.20, 0.30)


def check_range(field_name: str, value: Optional[float], lo: float, hi: float) -> Optional[str]:
    """Return an error message if value is missing or outside [lo, hi]."""
    if value is None or value != value:
        return f"{field_name} is missing"
    if value < lo or value > hi:
        return f"{field_name}={value} is outside the allowed range [{lo}, {hi}]"
    return None


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    for field, (lo, hi) in RANGE_RULES.items():
        msg = check_range(field, getattr(project, field, None), lo, hi)
        if msg:
            errors.append(msg)

    if not project.name:
        errors.append("project name must not be empty")

    if project.business_circle_type not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"business district type '{project.business_circle_type}' is not a standard type; "
            f"standard types: {', '.join(BUSINESS_CIRCLE_TYPES)}"
        )

    cats = project.categories
    if not cats:
        warnings.append("no category composition given; default category appeal is used")
    else:
        if any(v < 0 for v in cats.values()):
            errors.append("category ratios must not be negative")
        total = sum(cats.values())
        if abs(total - 1.0) > 0.01 and abs(total - 100.0) > 0.5:
            warnings.append(
                f"category ratios sum to {total:.3f}; they will be normalised to 100%"
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio > 0.9:
        warnings.append(
            f"variable cost ratios total {variable_ratio * 100:.1f}% of price, "
            "leaving less than 10% contribution; check the inputs"
        )
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be 0 months")
    if project.monthly_rent > 0 and project.daily_customers == 0:
        warnings.append("rent is set but daily customer flow is zero; forecast will be zero")
    if project.conversion_rate == 0:
        warnings.append("conversion rate is zero; the default in-store conversion will be used")
    return errors, warnings


def benchmark_comparison(project: Project, analysis_results: Optional[dict] = None) -> List[str]:
    """Compare key metrics with industry benchmark ranges and describe deviations."""
    messages: List[str] = []
    for field, (lo, hi, label) in BENCHMARKS.items():
        value = float(getattr(project, field, 0.0))
        if value < lo:
            messages.append(f"{label} {value:.3f} is below the industry benchmark {lo}-{hi}")
        elif value > hi:
            messages.append(f"{label} {value:.3f} is above the industry benchmark {lo}-{hi}")

    if analysis_results:
        revenue = float(analysis_results.get("monthly_revenue", 0.0))
        gm = float(analysis_results.get("gross_profit_margin", 0.0))
        if gm < GROSS_MARGIN_BENCHMARK[0]:
            messages.append(
                f"gross profit margin {gm:.1f}% is below the benchmark {GROSS_MARGIN_BENCHMARK[0]:.0f}-"
                f"{GROSS_MARGIN_BENCHMARK[1]:.0f}%"
            )
        if revenue > 0:
            rent_ratio = project.monthly_rent / revenue
            labor_ratio = project.monthly_labor_cost / revenue
            if rent_ratio > RENT_RATIO_BENCHMARK[1]:
                messages.append(
                    f"rent is {rent_ratio * 100:.1f}% of revenue, above the benchmark "
                    f"{RENT_RATIO_BENCHMARK[0] * 100:.0f}-{RENT_RATIO_BENCHMARK[1] * 100:.0f}%"
                )
            if labor_ratio > LABOR_RATIO_BENCHMARK[1]:
                messages.append(
                    f"labor cost is {labor_ratio * 100:.1f}% of revenue, above the benchmark "
                    f"{LABOR_RATIO_BENCHMARK[0] * 100:.0f}-{LABOR_RATIO_BENCHMARK[1] * 100:.0f}%"
                )
    return messages
